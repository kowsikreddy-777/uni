"""
Simple Redis-based rate limiting middleware.
Uses sliding window counter per IP address.
Falls back gracefully if Redis is unavailable.
"""
import time
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

# Endpoints exempt from rate limiting
EXEMPT_PATHS = {"/api/v1/health", "/docs", "/redoc", "/openapi.json"}

# Rate limit tiers (requests per window_seconds)
LIMITS = {
    "/api/v1/auth/login":       (10, 60),   # 10 req/min — brute force protection
    "/api/v1/auth/otp/request": (5,  60),   # 5 req/min
    "default":                  (200, 60),  # 200 req/min per IP for everything else
}


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, redis_client=None):
        super().__init__(app)
        self._redis = redis_client  # optional static client; falls back to app.state.redis

    async def dispatch(self, request: Request, call_next) -> Response:
        # Skip OPTIONS (CORS preflight) and exempt paths
        if request.method == "OPTIONS" or request.url.path in EXEMPT_PATHS:
            return await call_next(request)

        # Resolve redis: prefer injected client, then app.state, then skip
        redis = self._redis
        if redis is None:
            redis = getattr(getattr(request, 'app', None), 'state', None)
            redis = getattr(redis, 'redis', None) if redis else None

        if redis is None:
            return await call_next(request)

        try:
            ip = request.client.host if request.client else "unknown"
            path = request.url.path

            # Pick limit tier
            limit, window = LIMITS.get(path, LIMITS["default"])

            key = f"rl:{ip}:{path}:{int(time.time() // window)}"
            count = await redis.incr(key)
            if count == 1:
                await redis.expire(key, window)

            if count > limit:
                return JSONResponse(
                    status_code=429,
                    content={
                        "success": False,
                        "message": "Too many requests. Please slow down.",
                        "retry_after": window,
                    },
                    headers={"Retry-After": str(window)},
                )
        except Exception:
            # Redis unavailable — fail open (don't block requests)
            pass

        return await call_next(request)
