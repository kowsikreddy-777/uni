from typing import Annotated
from fastapi import Depends, Header, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.core.exceptions import UnauthorizedError, TenantNotFoundError
from app.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False, scheme_name="BearerAuth")


async def get_tenant_id(request: Request) -> str:
    tenant_id = getattr(request.state, "tenant_id", None)
    if not tenant_id:
        raise TenantNotFoundError()
    return tenant_id


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: AsyncSession = Depends(get_db),
):
    if not credentials:
        raise UnauthorizedError("Bearer token required")

    payload = decode_token(credentials.credentials)
    if not payload or payload.get("type") != "access":
        raise UnauthorizedError("Invalid or expired token")

    user_id = payload.get("sub")
    tenant_id = payload.get("tenant_id")

    if not user_id or not tenant_id:
        raise UnauthorizedError("Malformed token")

    # Lazy import to avoid circular deps
    from app.repositories.user import UserRepository
    repo = UserRepository(db)
    user = await repo.get_by_id(user_id, tenant_id)

    if not user or not user.is_active:
        raise UnauthorizedError("User not found or inactive")

    # Inject into request state for audit middleware
    request.state.user_id = str(user.id)
    request.state.tenant_id = tenant_id

    return user


# Typed aliases for cleaner endpoint signatures
DBSession = Annotated[AsyncSession, Depends(get_db)]
TenantID = Annotated[str, Depends(get_tenant_id)]
