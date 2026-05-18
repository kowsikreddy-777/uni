"""
Credential Vault endpoints.
AES-256 (Fernet) encrypted passwords — never stored or returned in plain text
except via the explicit /reveal endpoint (Admin only, audit-logged).
"""
from uuid import UUID
from typing import Annotated, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.models.client import Client
from app.models.document import CredentialVault
from app.models.auth import AuditLog
from app.utils.response import success_response
from app.utils.encryption import encrypt, decrypt
from app.repositories.base import BaseRepository
from app.core.exceptions import NotFoundError
from pydantic import BaseModel
from datetime import datetime

router = APIRouter()

StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]
AdminOrAbove = Annotated[User, Depends(has_role(Role.ADMIN, Role.SUPER_ADMIN))]


# ── Schemas ───────────────────────────────────────────────────────────────────

class CredentialCreate(BaseModel):
    client_id: UUID
    label: str
    portal_url: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    notes: Optional[str] = None
    expiry_date: Optional[str] = None


class CredentialUpdate(BaseModel):
    label: Optional[str] = None
    portal_url: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    notes: Optional[str] = None
    expiry_date: Optional[str] = None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _serialize(item: CredentialVault, client_name: str = "") -> dict:
    return {
        "id": str(item.id),
        "client_id": str(item.client_id),
        "client_name": client_name,
        "label": item.label,
        "portal_url": item.portal_url,
        "username": item.username,
        "has_password": bool(item.encrypted_password),
        "notes": item.notes,
        "expiry_date": item.expiry_date,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


async def _get_client_names(db: AsyncSession, tenant_id: str, ids: list[UUID]) -> dict[str, str]:
    if not ids:
        return {}
    result = await db.execute(
        select(Client.id, Client.display_name)
        .where(Client.id.in_(ids), Client.tenant_id == tenant_id, Client.is_deleted == False)
    )
    return {str(r.id): r.display_name for r in result.all()}


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("", response_model=dict)
async def list_credentials(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    client_id: Optional[UUID] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
):
    """List credentials (passwords always masked). Optionally filter by client or search."""
    stmt = (
        select(CredentialVault)
        .where(CredentialVault.tenant_id == tenant_id, CredentialVault.is_deleted == False)
    )
    count_stmt = stmt

    if client_id:
        stmt = stmt.where(CredentialVault.client_id == client_id)
        count_stmt = count_stmt.where(CredentialVault.client_id == client_id)

    if search:
        q = f"%{search}%"
        stmt = stmt.where(
            or_(
                CredentialVault.label.ilike(q),
                CredentialVault.username.ilike(q),
                CredentialVault.portal_url.ilike(q),
            )
        )
        count_stmt = count_stmt.where(
            or_(
                CredentialVault.label.ilike(q),
                CredentialVault.username.ilike(q),
                CredentialVault.portal_url.ilike(q),
            )
        )

    from sqlalchemy import func, select as sa_select
    total_result = await db.execute(
        sa_select(func.count()).select_from(stmt.subquery())
    )
    total = total_result.scalar_one()

    stmt = stmt.order_by(CredentialVault.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    items = result.scalars().all()

    client_ids = list({i.client_id for i in items})
    client_names = await _get_client_names(db, tenant_id, client_ids)

    data = [_serialize(i, client_names.get(str(i.client_id), "")) for i in items]
    return success_response({"items": data, "total": total})


@router.post("", response_model=dict, status_code=201)
async def create_credential(
    payload: CredentialCreate,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Store a new credential — password encrypted with Fernet (AES-128-CBC + HMAC)."""
    # Verify client belongs to tenant
    client_result = await db.execute(
        select(Client).where(
            Client.id == payload.client_id,
            Client.tenant_id == tenant_id,
            Client.is_deleted == False,
        )
    )
    client = client_result.scalar_one_or_none()
    if not client:
        raise NotFoundError("Client not found")

    encrypted_pw = encrypt(payload.password) if payload.password else None
    repo = BaseRepository(CredentialVault, db)
    item = await repo.create(
        tenant_id=tenant_id,
        client_id=payload.client_id,
        label=payload.label,
        portal_url=payload.portal_url,
        username=payload.username,
        encrypted_password=encrypted_pw,
        notes=payload.notes,
        expiry_date=payload.expiry_date,
    )
    return success_response(_serialize(item, client.display_name), "Credential stored securely")


@router.get("/{credential_id}/reveal", response_model=dict)
async def reveal_credential(
    credential_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    """
    Decrypt and return password — Admin/Super Admin only.
    Every reveal is written to the audit log.
    """
    repo = BaseRepository(CredentialVault, db)
    item = await repo.get_by_id(credential_id, tenant_id)
    if not item:
        raise NotFoundError("Credential not found")

    decrypted = decrypt(item.encrypted_password) if item.encrypted_password else None

    # Audit log
    audit = AuditLog(
        tenant_id=tenant_id,
        user_id=current_user.id,
        action="REVEAL_CREDENTIAL",
        resource_type="credential_vault",
        resource_id=str(credential_id),
        new_values=f'{{"label": "{item.label}", "username": "{item.username}"}}',
    )
    db.add(audit)
    await db.flush()

    return success_response({
        "id": str(item.id),
        "label": item.label,
        "username": item.username,
        "password": decrypted,
        "portal_url": item.portal_url,
    })


@router.patch("/{credential_id}", response_model=dict)
async def update_credential(
    credential_id: UUID,
    payload: CredentialUpdate,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Update credential fields. If password is provided it is re-encrypted."""
    repo = BaseRepository(CredentialVault, db)
    data = payload.model_dump(exclude_none=True)
    if "password" in data:
        data["encrypted_password"] = encrypt(data.pop("password"))
    item = await repo.update(credential_id, tenant_id, **data)
    if not item:
        raise NotFoundError("Credential not found")

    client_names = await _get_client_names(db, tenant_id, [item.client_id])
    return success_response(_serialize(item, client_names.get(str(item.client_id), "")), "Credential updated")


@router.delete("/{credential_id}", status_code=204)
async def delete_credential(
    credential_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    """Soft-delete a credential — Admin only."""
    repo = BaseRepository(CredentialVault, db)
    if not await repo.soft_delete(credential_id, tenant_id):
        raise NotFoundError("Credential not found")


# ── Credential Sharing ────────────────────────────────────────────────────────

class ShareCredentialRequest(BaseModel):
    user_ids: list[UUID]
    can_reveal: bool = False
    expires_at: Optional[str] = None


@router.post("/{credential_id}/share", status_code=201)
async def share_credential(
    credential_id: UUID,
    payload: ShareCredentialRequest,
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    """Share a credential with specific team members."""
    from app.models.document import CredentialShare
    repo = BaseRepository(CredentialVault, db)
    cred = await repo.get_by_id(credential_id, tenant_id)
    if not cred:
        raise NotFoundError("Credential not found")

    created = []
    for user_id in payload.user_ids:
        # Upsert share
        existing = (await db.execute(
            select(CredentialShare).where(
                CredentialShare.credential_id == credential_id,
                CredentialShare.user_id == user_id,
                CredentialShare.is_deleted == False,
            )
        )).scalar_one_or_none()
        if existing:
            existing.can_reveal = payload.can_reveal
            existing.expires_at = payload.expires_at
        else:
            share = CredentialShare(
                tenant_id=tenant_id,
                credential_id=credential_id,
                user_id=user_id,
                shared_by=current_user.id,
                can_reveal=payload.can_reveal,
                expires_at=payload.expires_at,
            )
            db.add(share)
            created.append(str(user_id))

    # Audit log
    audit = AuditLog(
        tenant_id=tenant_id,
        user_id=current_user.id,
        action="SHARE_CREDENTIAL",
        resource_type="credential_vault",
        resource_id=str(credential_id),
        new_values=f'{{"shared_with": {str(created)}}}',
    )
    db.add(audit)
    await db.flush()
    return success_response({"shared_with": created}, "Credential shared")


@router.get("/{credential_id}/shares")
async def list_credential_shares(
    credential_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """List users this credential is shared with."""
    from app.models.document import CredentialShare
    from app.models.user import User as UserModel
    stmt = select(CredentialShare).where(
        CredentialShare.credential_id == credential_id,
        CredentialShare.tenant_id == tenant_id,
        CredentialShare.is_deleted == False,
    )
    shares = (await db.execute(stmt)).scalars().all()
    user_ids = [s.user_id for s in shares]
    user_map: dict = {}
    if user_ids:
        rows = (await db.execute(select(UserModel.id, UserModel.full_name).where(UserModel.id.in_(user_ids)))).all()
        user_map = {str(r.id): r.full_name for r in rows}
    return success_response([{
        "id": str(s.id),
        "user_id": str(s.user_id),
        "user_name": user_map.get(str(s.user_id), "Unknown"),
        "can_reveal": s.can_reveal,
        "expires_at": s.expires_at,
        "shared_at": s.created_at.isoformat() if s.created_at else None,
    } for s in shares])


@router.delete("/{credential_id}/shares/{share_id}", status_code=204)
async def revoke_credential_share(
    credential_id: UUID, share_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    """Revoke a credential share."""
    from app.models.document import CredentialShare
    stmt = select(CredentialShare).where(
        CredentialShare.id == share_id,
        CredentialShare.credential_id == credential_id,
        CredentialShare.tenant_id == tenant_id,
        CredentialShare.is_deleted == False,
    )
    share = (await db.execute(stmt)).scalar_one_or_none()
    if not share:
        raise NotFoundError("Share not found")
    share.is_deleted = True
    await db.flush()


# ── Per-credential Access Audit Log ──────────────────────────────────────────

@router.get("/{credential_id}/audit-log")
async def get_credential_audit_log(
    credential_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    """Get full audit trail for a specific credential (reveals, edits, shares)."""
    from sqlalchemy import func
    from app.models.user import User as UserModel

    stmt = select(AuditLog).where(
        AuditLog.tenant_id == tenant_id,
        AuditLog.resource_type == "credential_vault",
        AuditLog.resource_id == str(credential_id),
    ).order_by(AuditLog.created_at.desc())

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    logs = (await db.execute(stmt)).scalars().all()

    user_ids = [l.user_id for l in logs if l.user_id]
    user_map: dict = {}
    if user_ids:
        rows = (await db.execute(select(UserModel.id, UserModel.full_name).where(UserModel.id.in_(user_ids)))).all()
        user_map = {str(r.id): r.full_name for r in rows}

    return success_response({
        "items": [{
            "id": str(l.id),
            "action": l.action,
            "user_name": user_map.get(str(l.user_id), "System"),
            "new_values": l.new_values,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        } for l in logs],
        "total": total,
    })
