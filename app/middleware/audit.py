import time
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from app.core.logging import logger

_SKIP_AUDIT = {
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/api/v1/openapi.json",
}


class AuditMiddleware(BaseHTTPMiddleware):
    """Logs every request with timing, tenant, and user context."""

    async def dispatch(self, request: Request, call_next):
        if request.url.path in _SKIP_AUDIT:
            return await call_next(request)

        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.error(f"Unhandled error in {request.method} {request.url.path}: {exc}")
            raise

        duration_ms = (time.perf_counter() - start) * 1000

        tenant_id = getattr(request.state, "tenant_id", "unknown")
        user_id   = getattr(request.state, "user_id",   "anonymous")

        logger.info(
            f"{request.method} {request.url.path} "
            f"status={response.status_code} "
            f"duration={duration_ms:.0f}ms "
            f"tenant={tenant_id} user={user_id} "
            f"ip={request.client.host if request.client else 'unknown'}"
        )

        if duration_ms > 500:
            logger.warning(f"SLOW RESPONSE: {request.url.path} took {duration_ms:.0f}ms")

        return response
