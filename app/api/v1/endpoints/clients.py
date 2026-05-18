import csv
import io
from typing import Annotated, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query, UploadFile, File
from fastapi.responses import StreamingResponse

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.schemas.client import ClientCreate, ClientUpdate, ClientResponse, ClientListResponse
from app.services.client import ClientService
from app.utils.response import success_response

router = APIRouter()

AdminOrAbove = Annotated[User, Depends(has_role(Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]
StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]


@router.get("", response_model=ClientListResponse)
async def list_clients(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None),
    status: str | None = Query(None),
    client_type: str | None = Query(None),
    assigned_to: UUID | None = Query(None),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc"),
    client_group: str | None = Query(None),
    file_number: str | None = Query(None),
):
    """List clients with pagination, search, and filtering. Cached 60s per tenant."""
    import json
    from app.db.redis import get_redis

    # Only cache simple unfiltered first-page requests
    use_cache = not any([search, status, client_type, assigned_to]) and page == 1 and page_size == 20

    if use_cache:
        try:
            r = await get_redis()
            if r:
                cache_key = f"clients:list:{tenant_id}:{sort_by}:{sort_order}"
                cached = await r.get(cache_key)
                if cached:
                    return json.loads(cached)
        except Exception:
            pass

    svc = ClientService(db)
    result = await svc.list_clients(
        tenant_id=tenant_id,
        page=page,
        page_size=page_size,
        search=search,
        status=status,
        client_type=client_type,
        assigned_to=assigned_to,
        sort_by=sort_by,
        sort_order=sort_order,
        client_group=client_group,
        file_number=file_number,
    )

    if use_cache:
        try:
            r = await get_redis()
            if r:
                await r.setex(cache_key, 60, json.dumps(result, default=str))
        except Exception:
            pass

    return result


@router.post("", response_model=ClientResponse, status_code=201)
async def create_client(
    payload: ClientCreate,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    from app.api.v1.endpoints.subscriptions import check_client_limit
    await check_client_limit(tenant_id, db)
    svc = ClientService(db)
    return await svc.create_client(tenant_id=tenant_id, payload=payload, created_by=current_user.id)


# ── Stats (before /{client_id}) ───────────────────────────────────────────────
@router.get("/groups")
async def list_client_groups(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """
    List all unique client groups for this tenant.
    Used by filter dropdowns and the group management UI (Practive parity).
    """
    from sqlalchemy import select, distinct
    from app.models.client import Client

    rows = (await db.execute(
        select(distinct(Client.client_group))
        .where(
            Client.tenant_id == tenant_id,
            Client.is_deleted == False,
            Client.client_group.isnot(None),
            Client.client_group != "",
        )
        .order_by(Client.client_group)
    )).scalars().all()

    return success_response({"groups": list(rows), "total": len(rows)})


@router.get("/stats", response_model=dict)
async def get_client_stats(    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Summary counts by status and type."""
    from sqlalchemy import select, func
    from app.models.client import Client

    rows = await db.execute(
        select(Client.status, func.count().label("cnt"))
        .where(Client.tenant_id == tenant_id, Client.is_deleted == False)
        .group_by(Client.status)
    )
    by_status = {r.status: r.cnt for r in rows.all()}

    rows2 = await db.execute(
        select(Client.client_type, func.count().label("cnt"))
        .where(Client.tenant_id == tenant_id, Client.is_deleted == False)
        .group_by(Client.client_type)
    )
    by_type = {r.client_type: r.cnt for r in rows2.all()}

    total = sum(by_status.values())
    portal_row = await db.execute(
        select(func.count())
        .where(Client.tenant_id == tenant_id, Client.is_deleted == False, Client.portal_enabled == True)
    )
    portal_enabled = portal_row.scalar_one()

    return success_response({
        "total": total,
        "by_status": by_status,
        "by_type": by_type,
        "portal_enabled": portal_enabled,
        "active": by_status.get("active", 0),
        "inactive": by_status.get("inactive", 0),
        "prospect": by_status.get("prospect", 0),
    })


# ── Export CSV (before /{client_id}) ─────────────────────────────────────────
@router.get("/export")
async def export_clients(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    status: Optional[str] = Query(None),
    client_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
):
    """Export all matching clients as CSV download."""
    svc = ClientService(db)
    clients_resp = await svc.list_clients(
        tenant_id=tenant_id,
        page=1,
        page_size=5000,
        search=search,
        status=status,
        client_type=client_type,
        assigned_to=None,
        sort_by="display_name",
        sort_order="asc",
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Name", "Type", "Status", "Email", "Phone",
        "PAN", "GSTIN", "City", "State", "Pincode",
        "Address", "Portal Enabled", "Tags", "Notes", "Created At",
    ])
    for c in clients_resp.items:
        writer.writerow([
            c.display_name, c.client_type, c.status,
            c.email or "", c.phone or "",
            c.pan or "", c.gstin or "",
            c.city or "", c.state or "", c.pincode or "",
            c.address or "",
            "Yes" if c.portal_enabled else "No",
            c.tags or "", c.notes or "",
            c.created_at.strftime("%Y-%m-%d") if c.created_at else "",
        ])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=clients.csv"},
    )


@router.get("/{client_id}", response_model=ClientResponse)
async def get_client(
    client_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    svc = ClientService(db)
    return await svc.get_client(client_id=client_id, tenant_id=tenant_id)


@router.patch("/{client_id}", response_model=ClientResponse)
async def update_client(
    client_id: UUID,
    payload: ClientUpdate,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    svc = ClientService(db)
    return await svc.update_client(
        client_id=client_id, tenant_id=tenant_id, payload=payload, updated_by=current_user.id
    )


@router.delete("/{client_id}", status_code=204)
async def delete_client(
    client_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    svc = ClientService(db)
    await svc.soft_delete_client(client_id=client_id, tenant_id=tenant_id)


@router.post("/import")
async def bulk_import_clients(
    file: UploadFile,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    """Bulk import clients from CSV/Excel."""
    svc = ClientService(db)
    result = await svc.bulk_import(tenant_id=tenant_id, file=file)
    return result


from app.core.exceptions import NotFoundError


# ── Contact Hierarchy ─────────────────────────────────────────────────────────
@router.get("/{client_id}/contacts")
async def list_contacts(client_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """List contacts for a client (SOW: contact hierarchy)."""
    from sqlalchemy import select
    from app.models.client import Contact
    stmt = select(Contact).where(
        Contact.client_id == client_id,
        Contact.tenant_id == tenant_id,
        Contact.is_deleted == False,
    ).order_by(Contact.is_primary.desc())
    contacts = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(c.id), "full_name": c.full_name, "designation": c.designation,
        "email": c.email, "phone": c.phone, "is_primary": c.is_primary,
        "department": c.department,
    } for c in contacts])


@router.post("/{client_id}/contacts", status_code=201)
async def create_contact(
    client_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    full_name: str = "",
    designation: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    is_primary: bool = False,
    department: str | None = None,
):
    """Add a contact to a client."""
    from app.models.client import Contact
    from app.repositories.base import BaseRepository
    repo = BaseRepository(Contact, db)
    contact = await repo.create(
        tenant_id=tenant_id,
        client_id=client_id,
        full_name=full_name,
        designation=designation,
        email=email,
        phone=phone,
        is_primary=is_primary,
        department=department,
    )
    return success_response({"id": str(contact.id), "full_name": contact.full_name})


@router.delete("/{client_id}/contacts/{contact_id}", status_code=204)
async def delete_contact(
    client_id: UUID, contact_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    from app.models.client import Contact
    from app.repositories.base import BaseRepository
    repo = BaseRepository(Contact, db)
    if not await repo.soft_delete(contact_id, tenant_id):
        raise NotFoundError("Contact not found")


# ── Relationship History ──────────────────────────────────────────────────────
@router.get("/{client_id}/relationship-history")
async def list_relationship_history(
    client_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Client relationship history — meetings, calls, proposals (SOW: relationship history)."""
    from sqlalchemy import select
    from app.models.client import ClientRelationshipHistory
    stmt = select(ClientRelationshipHistory).where(
        ClientRelationshipHistory.client_id == client_id,
        ClientRelationshipHistory.tenant_id == tenant_id,
        ClientRelationshipHistory.is_deleted == False,
    ).order_by(ClientRelationshipHistory.event_date.desc())
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(h.id), "event_type": h.event_type, "summary": h.summary,
        "event_date": h.event_date, "recorded_by": str(h.recorded_by),
    } for h in items])


@router.post("/{client_id}/relationship-history", status_code=201)
async def add_relationship_history(
    client_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    event_type: str = "meeting",
    summary: str = "",
    event_date: str = "",
):
    """Record a relationship event for a client."""
    from app.models.client import ClientRelationshipHistory
    from app.repositories.base import BaseRepository
    from datetime import datetime, timezone
    repo = BaseRepository(ClientRelationshipHistory, db)
    entry = await repo.create(
        tenant_id=tenant_id,
        client_id=client_id,
        event_type=event_type,
        summary=summary,
        recorded_by=current_user.id,
        event_date=event_date or datetime.now(timezone.utc).date().isoformat(),
    )
    return success_response({"id": str(entry.id), "event_type": entry.event_type})


# ── Client Portal Access ──────────────────────────────────────────────────────

# ── Client Tags / Groups ──────────────────────────────────────────────────────

@router.get("/{client_id}/tags")
async def get_client_tags(client_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """Get tags/groups for a client. SOW Client Management: 'tags/groups'."""
    from sqlalchemy import select
    from app.models.client import Client
    stmt = select(Client.tags).where(Client.id == client_id, Client.tenant_id == tenant_id, Client.is_deleted == False)
    result = (await db.execute(stmt)).scalar_one_or_none()
    if result is None:
        raise NotFoundError("Client not found")
    tags = [t.strip() for t in result.split(",") if t.strip()] if result else []
    return success_response({"client_id": str(client_id), "tags": tags})


@router.patch("/{client_id}/tags")
async def update_client_tags(
    client_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    tags: str = "",
):
    """
    Update tags/groups for a client (comma-separated).
    SOW Client Management: 'tags/groups'.
    """
    from sqlalchemy import select
    from app.models.client import Client
    stmt = select(Client).where(Client.id == client_id, Client.tenant_id == tenant_id, Client.is_deleted == False)
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client not found")
    client.tags = tags
    await db.flush()
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []
    return success_response({"client_id": str(client_id), "tags": tag_list}, "Tags updated")


# ── Service Packages ─────────────────────────────────────────────────────────

@router.get("/{client_id}/service-packages")
async def list_client_service_packages(
    client_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """List service packages assigned to a client."""
    from sqlalchemy import select
    from app.models.client import ClientServicePackage, ServicePackage
    stmt = (
        select(ClientServicePackage, ServicePackage)
        .join(ServicePackage, ServicePackage.id == ClientServicePackage.package_id)
        .where(
            ClientServicePackage.client_id == client_id,
            ClientServicePackage.tenant_id == tenant_id,
            ClientServicePackage.is_deleted == False,
        )
    )
    rows = (await db.execute(stmt)).all()
    return success_response([{
        "id": str(r.ClientServicePackage.id),
        "package_id": str(r.ServicePackage.id),
        "name": r.ServicePackage.name,
        "description": r.ServicePackage.description,
        "base_price": float(r.ServicePackage.base_price or 0),
        "custom_price": float(r.ClientServicePackage.custom_price) if r.ClientServicePackage.custom_price else None,
        "services": r.ServicePackage.services,
        "notes": r.ClientServicePackage.notes,
    } for r in rows])


@router.post("/{client_id}/service-packages", status_code=201)
async def assign_service_package(
    client_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    package_id: str = "",
    custom_price: float | None = None,
    notes: str | None = None,
):
    """Assign a service package to a client."""
    from app.models.client import ClientServicePackage
    from app.repositories.base import BaseRepository
    import uuid as _uuid
    repo = BaseRepository(ClientServicePackage, db)
    csp = await repo.create(
        tenant_id=tenant_id,
        client_id=client_id,
        package_id=_uuid.UUID(package_id),
        custom_price=custom_price,
        notes=notes,
        assigned_by=current_user.id,
    )
    return success_response({"id": str(csp.id), "package_id": package_id})


@router.delete("/{client_id}/service-packages/{pkg_id}", status_code=204)
async def remove_service_package(
    client_id: UUID, pkg_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Remove a service package from a client."""
    from app.models.client import ClientServicePackage
    from app.repositories.base import BaseRepository
    repo = BaseRepository(ClientServicePackage, db)
    if not await repo.soft_delete(pkg_id, tenant_id):
        raise NotFoundError("Package assignment not found")


@router.post("/{client_id}/portal-access")
async def manage_portal_access(
    client_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
    enable: bool = True,
    phone: str | None = None,
):
    """
    Enable or disable client portal access.
    SOW Client Management: 'client portal access'.
    When enabling, creates a CLIENT-role user linked to this client (OTP login via phone).
    """
    from sqlalchemy import select
    from app.models.client import Client
    from app.models.user import User, UserRoleEnum
    from app.core.exceptions import BadRequestError

    stmt = select(Client).where(Client.id == client_id, Client.tenant_id == tenant_id, Client.is_deleted == False)
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client not found")

    if not enable:
        client.portal_enabled = False
        await db.flush()
        return success_response({"client_id": str(client_id), "portal_enabled": False}, "Portal access disabled")

    # Enable: create portal user if not exists
    if client.portal_user_id:
        client.portal_enabled = True
        await db.flush()
        return success_response({"client_id": str(client_id), "portal_enabled": True, "portal_user_id": str(client.portal_user_id)}, "Portal access enabled")

    contact_phone = phone or client.phone
    if not contact_phone:
        raise BadRequestError("Phone number required to enable portal access (OTP login)")

    portal_user = User(
        tenant_id=tenant_id,
        full_name=client.display_name,
        phone=contact_phone,
        email=client.email,
        role=UserRoleEnum.CLIENT,
        is_active=True,
        is_verified=False,
    )
    db.add(portal_user)
    await db.flush()

    client.portal_user_id = portal_user.id
    client.portal_enabled = True
    await db.flush()

    return success_response({
        "client_id": str(client_id),
        "portal_enabled": True,
        "portal_user_id": str(portal_user.id),
        "phone": contact_phone,
        "message": "Client can now log in via OTP at POST /api/v1/auth/otp/request",
    }, "Portal access enabled")


# ── Client Merge / Dedup ──────────────────────────────────────────────────────

from pydantic import BaseModel as _BaseModel


class MergeClientsRequest(_BaseModel):
    primary_client_id: str
    duplicate_client_ids: list[str]


@router.get("/duplicates")
async def find_duplicate_clients(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    """
    Find potential duplicate clients by matching on display_name similarity
    and email/phone overlap. Returns groups of likely duplicates.
    """
    from sqlalchemy import select, func
    from app.models.client import Client

    stmt = select(Client).where(
        Client.tenant_id == tenant_id,
        Client.is_deleted == False,
    ).order_by(Client.display_name)
    clients = (await db.execute(stmt)).scalars().all()

    # Group by normalised name (lowercase, strip spaces)
    name_map: dict[str, list] = {}
    for c in clients:
        key = c.display_name.lower().strip() if c.display_name else ""
        name_map.setdefault(key, []).append(c)

    # Also group by email
    email_map: dict[str, list] = {}
    for c in clients:
        if c.email:
            email_map.setdefault(c.email.lower().strip(), []).append(c)

    groups = []
    seen_ids: set = set()

    for key, group in name_map.items():
        if len(group) > 1:
            ids = [str(c.id) for c in group]
            if not any(i in seen_ids for i in ids):
                groups.append({
                    "match_type": "name",
                    "match_value": key,
                    "clients": [{"id": str(c.id), "display_name": c.display_name, "email": c.email, "phone": c.phone} for c in group],
                })
                seen_ids.update(ids)

    for email, group in email_map.items():
        if len(group) > 1:
            ids = [str(c.id) for c in group]
            if not any(i in seen_ids for i in ids):
                groups.append({
                    "match_type": "email",
                    "match_value": email,
                    "clients": [{"id": str(c.id), "display_name": c.display_name, "email": c.email, "phone": c.phone} for c in group],
                })
                seen_ids.update(ids)

    return success_response({"groups": groups, "total_groups": len(groups)})


@router.post("/merge")
async def merge_clients(
    payload: MergeClientsRequest,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    """
    Merge duplicate clients into a primary client.
    Reassigns all tasks, invoices, contracts, documents, timesheets,
    compliance items, and communications from duplicates to the primary,
    then soft-deletes the duplicates.
    """
    from sqlalchemy import select, update
    from app.models.client import Client
    from app.models.task import Task
    from app.models.billing import Invoice, Payment, Receipt, Expense, CreditNote
    from app.models.contract import Contract
    from app.models.document import Document
    from app.models.timesheet import TimeEntry
    from app.models.compliance import ComplianceCalendar
    from app.models.communication import CommunicationLog
    import uuid as _uuid

    primary_id = _uuid.UUID(payload.primary_client_id)
    dup_ids = [_uuid.UUID(d) for d in payload.duplicate_client_ids]

    # Verify primary exists
    primary = (await db.execute(
        select(Client).where(Client.id == primary_id, Client.tenant_id == tenant_id, Client.is_deleted == False)
    )).scalar_one_or_none()
    if not primary:
        raise NotFoundError("Primary client not found")

    # Verify all duplicates exist and belong to tenant
    dups = (await db.execute(
        select(Client).where(Client.id.in_(dup_ids), Client.tenant_id == tenant_id, Client.is_deleted == False)
    )).scalars().all()
    if len(dups) != len(dup_ids):
        from app.core.exceptions import BadRequestError
        raise BadRequestError("One or more duplicate clients not found")

    reassigned: dict[str, int] = {}

    async def _reassign(model, col_name: str):
        col = getattr(model, col_name)
        result = await db.execute(
            update(model).where(col.in_(dup_ids)).values({col_name: primary_id})
        )
        reassigned[model.__tablename__] = result.rowcount

    await _reassign(Task, "client_id")
    await _reassign(Invoice, "client_id")
    await _reassign(Payment, "client_id")
    await _reassign(Receipt, "client_id")
    await _reassign(Expense, "client_id")
    await _reassign(CreditNote, "client_id")
    await _reassign(Contract, "client_id")
    await _reassign(Document, "client_id")
    await _reassign(TimeEntry, "client_id")
    await _reassign(ComplianceCalendar, "client_id")
    await _reassign(CommunicationLog, "recipient_client_id")

    # Soft-delete duplicates
    for dup in dups:
        dup.is_deleted = True

    await db.flush()

    return success_response({
        "primary_client_id": str(primary_id),
        "merged_count": len(dups),
        "reassigned": reassigned,
    }, f"Merged {len(dups)} duplicate(s) into primary client")
