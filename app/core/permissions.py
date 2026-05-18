from enum import Enum
from typing import Literal
from fastapi import Depends
from sqlalchemy import select

from app.core.exceptions import ForbiddenError
from app.api.deps import get_current_user, DBSession, TenantID
from app.models.user import User


class Role(str, Enum):
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    MANAGER = "manager"
    EMPLOYEE = "employee"
    CLIENT = "client"


# Role hierarchy: higher index = more privilege
ROLE_HIERARCHY = [Role.CLIENT, Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN]


def has_role(*allowed_roles: Role):
    """Dependency factory — restricts endpoint to specific roles.
    SUPER_ADMIN always passes UNLESS the only allowed role is CLIENT
    (portal endpoints should remain client-only).
    """
    async def _check(current_user: User = Depends(get_current_user)):
        # Super admin bypasses all role checks EXCEPT client-only portal endpoints
        if current_user.role == Role.SUPER_ADMIN.value:
            client_only = len(allowed_roles) == 1 and allowed_roles[0] == Role.CLIENT
            if not client_only:
                return current_user
        if current_user.role not in [r.value for r in allowed_roles]:
            raise ForbiddenError(
                f"Role '{current_user.role}' is not permitted for this action."
            )
        return current_user
    return _check


def require_min_role(min_role: Role):
    """Dependency factory — allows min_role and above."""
    async def _check(current_user: User = Depends(get_current_user)):
        user_index = next(
            (i for i, r in enumerate(ROLE_HIERARCHY) if r.value == current_user.role),
            -1,
        )
        min_index = ROLE_HIERARCHY.index(min_role)
        if user_index < min_index:
            raise ForbiddenError()
        return current_user
    return _check


def require_permission(module: str, action: Literal["read", "write", "delete"]):
    """
    Dependency factory — checks granular per-module permission for the current user's role.
    Falls back to role-hierarchy check for super_admin/admin (always allowed).
    Usage:
        current_user: Annotated[User, Depends(require_permission("billing", "write"))]
    """
    async def _check(
        current_user: User = Depends(get_current_user),
        db: DBSession = Depends(),
        tenant_id: TenantID = Depends(),
    ):
        # super_admin always passes
        if current_user.role in ("super_admin", "admin"):
            return current_user

        # Load the role record to get permissions
        from app.models.role import Role as RoleModel, DEFAULT_PERMISSIONS
        stmt = select(RoleModel).where(
            RoleModel.tenant_id == tenant_id,
            RoleModel.name == current_user.role,
            RoleModel.is_deleted == False,
        )
        role_record = (await db.execute(stmt)).scalar_one_or_none()

        if role_record:
            perms = role_record.get_permissions()
        else:
            # Fall back to hardcoded defaults if role row not found
            perms = DEFAULT_PERMISSIONS.get(current_user.role, {})

        module_perms = perms.get(module, {})
        if not module_perms.get(action, False):
            raise ForbiddenError(
                f"Your role does not have '{action}' permission on '{module}'."
            )
        return current_user
    return _check
