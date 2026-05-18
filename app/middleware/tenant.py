from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import settings
from app.db.redis import RedisCache
from app.core.logging import logger

# Paths that bypass tenant resolution entirely
_PUBLIC_PREFIXES = (
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",          # bare openapi
    "/api/v1/openapi.json",   # versioned openapi (Swagger UI fetches this)
    "/api/v1/auth/",
    "/api/v1/portal/auth/login",   # portal login — no tenant header needed (tenant in body)
    "/api/v1/webhooks/razorpay",
    "/api/v1/tenants",        # Super Admin routes — no tenant context needed
    "/api/v1/admin",          # Super Admin admin routes — no tenant context needed
    "/uploads",               # Static file serving — avatars, logos, documents
)

cache = RedisCache(prefix="tenant")


class TenantMiddleware(BaseHTTPMiddleware):
    """
    Resolves tenant from (in priority order):
      1. X-Tenant-ID header  (UUID string)
      2. Host subdomain       slug.platform.com
      3. Custom domain        client's own domain (Redis-cached)

    Injects tenant_id into request.state for all downstream handlers.
    Super-admin domain bypasses tenant resolution.
    """

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        logger.debug(f"TenantMiddleware: {request.method} {path}")

        # Pass CORS preflight requests through — CORSMiddleware handles them
        if request.method == "OPTIONS":
            return await call_next(request)

        # Skip tenant resolution for public / auth / docs paths
        if path == "/" or any(path.startswith(p) for p in _PUBLIC_PREFIXES):
            return await call_next(request)

        logger.debug(f"TenantMiddleware: resolving tenant for {request.method} {path}")

        tenant_id = await self._resolve_tenant(request)
        if not tenant_id:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "message": "Tenant could not be resolved. Pass X-Tenant-ID header.",
                    "data": None,
                },
            )

        request.state.tenant_id = tenant_id

        # Block suspended tenants — check Redis cache first, then DB
        if tenant_id != "super_admin":
            suspended = await self._is_suspended(tenant_id, request)
            if suspended:
                return JSONResponse(
                    status_code=403,
                    content={
                        "success": False,
                        "message": "This account has been suspended. Please contact support.",
                        "data": None,
                    },
                )

        return await call_next(request)

    async def _resolve_tenant(self, request: Request) -> str | None:
        # 1. Explicit header — highest priority (mobile / API clients)
        header_tenant = request.headers.get(settings.TENANT_HEADER)
        if header_tenant:
            return header_tenant

        # 2. Subdomain / domain resolution
        host = request.headers.get("host", "")
        hostname = host.split(":")[0]

        # Super-admin domain — no tenant scoping needed
        if hostname == settings.SUPER_ADMIN_DOMAIN:
            request.state.is_super_admin_domain = True
            return "super_admin"

        # slug.platform.com  →  look up slug in Redis cache
        parts = hostname.split(".")
        if len(parts) >= 3:
            slug = parts[0]
            tenant_id = await self._safe_cache_get(f"slug:{slug}")
            if tenant_id:
                return tenant_id

        # Custom domain lookup
        return await self._safe_cache_get(f"domain:{hostname}")

    async def _safe_cache_get(self, key: str) -> str | None:
        """Redis lookup that never crashes the request if Redis is unavailable."""
        try:
            return await cache.get(key)
        except Exception as e:
            logger.warning(f"TenantMiddleware Redis lookup failed ({key}): {e}")
            return None

    async def _is_suspended(self, tenant_id: str, request: Request) -> bool:
        """Check if a tenant is suspended. Uses a 60s Redis cache to avoid DB hits per request."""
        cache_key = f"suspended:{tenant_id}"
        try:
            cached = await cache.get(cache_key)
            if cached is not None:
                return cached == "1"
        except Exception:
            pass

        # DB fallback
        try:
            from app.db.session import get_db
            from app.models.tenant import Tenant, TenantStatus
            from sqlalchemy import select
            import uuid as _uuid

            async for db in get_db():
                row = (await db.execute(
                    select(Tenant.status).where(
                        Tenant.id == _uuid.UUID(str(tenant_id)),
                        Tenant.is_deleted == False,
                    )
                )).scalar_one_or_none()

                is_suspended = row is not None and str(row) == TenantStatus.SUSPENDED.value
                try:
                    await cache.set(cache_key, "1" if is_suspended else "0", ttl=60)
                except Exception:
                    pass
                return is_suspended
        except Exception as e:
            logger.warning(f"TenantMiddleware suspension check failed: {e}")
        return False
