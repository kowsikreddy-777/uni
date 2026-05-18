"""
Roles & Permissions management.
Admins can view system roles, create custom roles, and update per-module permissions.
"""
from uuid import UUID
from typing import Optional
from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import DBSession, TenantID
from app.core.permissions import has_role, Role
from app.core.exceptions import NotFoundError, BadRequestError
from app.models.role import Role as RoleModel, DEFAULT_PERMISSIONS, PERMISSION_MODULES
from app.utils.response import success_response
from typing import Annotated
from app.models.user import User
from fastapi import Depends

router = APIRouter()
AdminOrAbove = Annotated[User, Depends(has_role(Role.ADMIN, Role.SUPER_ADMIN))]


class RoleCreate(BaseModel):
    name: str
    description: Optional[str] = None
    permissions: Optional[dict] = None  # {module: {read, write, delete}}


class RoleUpdate(BaseModel):
    description: Optional[str] = None
    permissions: Optional[dict] = None


def _fmt(role: RoleModel) -> dict:
    return {
        "id": str(role.id),
        "name": role.name,
        "description": role.description,
        "is_system": role.is_system,
        "permissions": role.get_permissions(),
        "created_at": role.created_at.isoformat(),
    }


@router.get("")
async def list_roles(db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    """List all roles for the tenant (system + custom)."""
    stmt = select(RoleModel).where(
        RoleModel.tenant_id == tenant_id,
        RoleModel.is_deleted == False,
    ).order_by(RoleModel.name)
    roles = (await db.execute(stmt)).scalars().all()
    return success_response([_fmt(r) for r in roles])


@router.get("/modules")
async def list_permission_modules(current_user: AdminOrAbove):
    """Return the list of modules that can have permissions configured."""
    return success_response(PERMISSION_MODULES)


@router.get("/defaults")
@router.get("/default-permissions")   # alias for frontend compatibility
async def get_default_permissions(current_user: AdminOrAbove):
    """Return the default permission matrix for all system roles."""
    return success_response(DEFAULT_PERMISSIONS)


@router.post("", status_code=201)
async def create_role(
    payload: RoleCreate,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    """Create a custom role with explicit permissions."""
    # Validate permissions structure
    if payload.permissions:
        for module, perms in payload.permissions.items():
            if module not in PERMISSION_MODULES:
                raise BadRequestError(f"Unknown module '{module}'. Valid: {PERMISSION_MODULES}")
            for action in perms:
                if action not in ("read", "write", "delete"):
                    raise BadRequestError(f"Invalid action '{action}'. Must be read/write/delete.")

    # Check name uniqueness
    existing = (await db.execute(
        select(RoleModel).where(
            RoleModel.tenant_id == tenant_id,
            RoleModel.name == payload.name.lower(),
            RoleModel.is_deleted == False,
        )
    )).scalar_one_or_none()
    if existing:
        raise BadRequestError(f"Role '{payload.name}' already exists")

    role = RoleModel(
        tenant_id=tenant_id,
        name=payload.name.lower(),
        description=payload.description,
        is_system=False,
        permissions=payload.permissions,
    )
    db.add(role)
    await db.flush()
    return success_response(_fmt(role), "Role created")


@router.get("/{role_id}")
async def get_role(role_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    stmt = select(RoleModel).where(
        RoleModel.id == role_id, RoleModel.tenant_id == tenant_id, RoleModel.is_deleted == False
    )
    role = (await db.execute(stmt)).scalar_one_or_none()
    if not role:
        raise NotFoundError("Role not found")
    return success_response(_fmt(role))


@router.patch("/{role_id}")
async def update_role(
    role_id: UUID,
    payload: RoleUpdate,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    """Update a role's description or permissions. System roles can have permissions updated but not deleted."""
    stmt = select(RoleModel).where(
        RoleModel.id == role_id, RoleModel.tenant_id == tenant_id, RoleModel.is_deleted == False
    )
    role = (await db.execute(stmt)).scalar_one_or_none()
    if not role:
        raise NotFoundError("Role not found")

    if payload.description is not None:
        role.description = payload.description

    if payload.permissions is not None:
        for module, perms in payload.permissions.items():
            if module not in PERMISSION_MODULES:
                raise BadRequestError(f"Unknown module '{module}'")
        role.permissions = payload.permissions

    await db.flush()
    return success_response(_fmt(role), "Role updated")


@router.delete("/{role_id}", status_code=204)
async def delete_role(
    role_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    """Delete a custom role. System roles cannot be deleted."""
    stmt = select(RoleModel).where(
        RoleModel.id == role_id, RoleModel.tenant_id == tenant_id, RoleModel.is_deleted == False
    )
    role = (await db.execute(stmt)).scalar_one_or_none()
    if not role:
        raise NotFoundError("Role not found")
    if role.is_system:
        raise BadRequestError("System roles cannot be deleted")
    role.is_deleted = True
    await db.flush()
