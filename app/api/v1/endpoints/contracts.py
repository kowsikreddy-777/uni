"""
Contract & Retainer Management endpoints.
"""
from uuid import UUID
from typing import Annotated, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, Query

from app.api.deps import DBSession, TenantID
from app.core.permissions import has_role, Role
from app.models.user import User
from app.repositories.base import BaseRepository
from app.models.contract import Contract, ContractType, ContractStatus
from app.core.exceptions import NotFoundError
from app.utils.response import success_response
from pydantic import BaseModel
from decimal import Decimal

router = APIRouter()
StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]
AdminOrAbove = Annotated[User, Depends(has_role(Role.ADMIN, Role.SUPER_ADMIN))]


class ContractCreate(BaseModel):
    title: str
    client_id: UUID
    contract_type: ContractType
    assigned_to: Optional[UUID] = None
    value: Optional[Decimal] = None
    hourly_rate: Optional[Decimal] = None
    retainer_amount: Optional[Decimal] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    auto_renew: bool = False
    renewal_period_months: int = 12
    scope_of_work: Optional[str] = None
    terms_and_conditions: Optional[str] = None
    notes: Optional[str] = None


class ContractUpdate(BaseModel):
    title: Optional[str] = None
    status: Optional[ContractStatus] = None
    assigned_to: Optional[UUID] = None
    value: Optional[Decimal] = None
    retainer_amount: Optional[Decimal] = None
    hourly_rate: Optional[Decimal] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    auto_renew: Optional[bool] = None
    renewal_period_months: Optional[int] = None
    scope_of_work: Optional[str] = None
    terms_and_conditions: Optional[str] = None
    notes: Optional[str] = None


def _serialize_contract(c: Contract, client_name: str | None = None, assignee_name: str | None = None) -> dict:
    return {
        "id": str(c.id),
        "title": c.title,
        "contract_number": c.contract_number,
        "client_id": str(c.client_id),
        "client_name": client_name,
        "assigned_to": str(c.assigned_to) if c.assigned_to else None,
        "assignee_name": assignee_name,
        "contract_type": c.contract_type,
        "status": c.status,
        "value": float(c.value) if c.value else None,
        "hourly_rate": float(c.hourly_rate) if c.hourly_rate else None,
        "retainer_amount": float(c.retainer_amount) if c.retainer_amount else None,
        "start_date": c.start_date.isoformat() if c.start_date else None,
        "end_date": c.end_date.isoformat() if c.end_date else None,
        "auto_renew": c.auto_renew,
        "renewal_period_months": c.renewal_period_months,
        "next_renewal_date": c.next_renewal_date.isoformat() if c.next_renewal_date else None,
        "scope_of_work": c.scope_of_work,
        "notes": c.notes,
        "created_at": c.created_at.isoformat(),
    }


@router.get("/stats")
async def get_contract_stats(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Return active/draft/expired counts with auto-status recalculation."""
    from sqlalchemy import select, func, case, update as sa_update
    from datetime import timezone

    now = datetime.now(timezone.utc)

    # Auto-expire contracts whose end_date has passed
    await db.execute(
        sa_update(Contract)
        .where(
            Contract.tenant_id == tenant_id,
            Contract.is_deleted == False,
            Contract.status == ContractStatus.ACTIVE,
            Contract.end_date < now,
        )
        .values(status=ContractStatus.EXPIRED)
    )
    await db.commit()

    stmt = select(
        func.count(Contract.id).label("total"),
        func.sum(case((Contract.status == ContractStatus.ACTIVE, 1), else_=0)).label("active"),
        func.sum(case((Contract.status == ContractStatus.DRAFT, 1), else_=0)).label("draft"),
        func.sum(case((Contract.status == ContractStatus.EXPIRED, 1), else_=0)).label("expired"),
        func.sum(case((Contract.status == ContractStatus.TERMINATED, 1), else_=0)).label("terminated"),
        func.sum(case((Contract.status == ContractStatus.RENEWED, 1), else_=0)).label("renewed"),
    ).where(Contract.tenant_id == tenant_id, Contract.is_deleted == False)
    row = (await db.execute(stmt)).one()

    # Total contract value (active only)
    val_stmt = select(func.sum(Contract.value)).where(
        Contract.tenant_id == tenant_id,
        Contract.is_deleted == False,
        Contract.status == ContractStatus.ACTIVE,
    )
    total_value = (await db.execute(val_stmt)).scalar_one() or 0

    return success_response({
        "total": row.total or 0,
        "active": row.active or 0,
        "pending": row.draft or 0,
        "expired": row.expired or 0,
        "terminated": row.terminated or 0,
        "total_active_value": float(total_value),
    })


@router.get("")
async def list_contracts(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    status: Optional[str] = None,
    client_id: Optional[UUID] = None,
    contract_type: Optional[str] = None,
    search: Optional[str] = None,
):
    from sqlalchemy import select, func, or_
    from app.models.client import Client
    from app.models.user import User as UserModel

    stmt = select(Contract).where(Contract.tenant_id == tenant_id, Contract.is_deleted == False)
    count_stmt = select(func.count()).select_from(Contract).where(
        Contract.tenant_id == tenant_id, Contract.is_deleted == False
    )

    if status and status != "all":
        stmt = stmt.where(Contract.status == status)
        count_stmt = count_stmt.where(Contract.status == status)
    if client_id:
        stmt = stmt.where(Contract.client_id == client_id)
        count_stmt = count_stmt.where(Contract.client_id == client_id)
    if contract_type:
        stmt = stmt.where(Contract.contract_type == contract_type)
        count_stmt = count_stmt.where(Contract.contract_type == contract_type)
    if search:
        like = f"%{search}%"
        f = or_(Contract.title.ilike(like), Contract.contract_number.ilike(like))
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    total = (await db.execute(count_stmt)).scalar_one()
    stmt = stmt.order_by(Contract.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    contracts = (await db.execute(stmt)).scalars().all()

    # Batch-load names
    client_ids = {c.client_id for c in contracts if c.client_id}
    user_ids = {c.assigned_to for c in contracts if c.assigned_to}
    clients_map: dict = {}
    users_map: dict = {}
    if client_ids:
        rows = (await db.execute(select(Client.id, Client.display_name).where(Client.id.in_(client_ids)))).all()
        clients_map = {str(r.id): r.display_name for r in rows}
    if user_ids:
        rows = (await db.execute(select(UserModel.id, UserModel.full_name).where(UserModel.id.in_(user_ids)))).all()
        users_map = {str(r.id): r.full_name for r in rows}

    items = [
        _serialize_contract(c, clients_map.get(str(c.client_id)), users_map.get(str(c.assigned_to)) if c.assigned_to else None)
        for c in contracts
    ]
    return success_response({"items": items, "total": total, "page": page, "page_size": page_size})


@router.post("", status_code=201)
async def create_contract(payload: ContractCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select, func
    repo = BaseRepository(Contract, db)
    stmt = select(func.count()).select_from(Contract).where(Contract.tenant_id == tenant_id)
    count = (await db.execute(stmt)).scalar_one()
    contract = await repo.create(
        tenant_id=tenant_id,
        contract_number=f"CON-{str(count + 1).zfill(5)}",
        **payload.model_dump(exclude_none=True),
    )
    return success_response(_serialize_contract(contract), "Contract created")


@router.get("/{contract_id}")
async def get_contract(contract_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    repo = BaseRepository(Contract, db)
    contract = await repo.get_by_id(contract_id, tenant_id)
    if not contract:
        raise NotFoundError("Contract not found")
    return success_response(_serialize_contract(contract))


@router.patch("/{contract_id}/status")
async def update_contract_status(
    contract_id: UUID, status: str,
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    """Manually set contract status."""
    valid = {s.value for s in ContractStatus}
    if status not in valid:
        from app.core.exceptions import BadRequestError
        raise BadRequestError(f"Invalid status. Must be one of: {', '.join(sorted(valid))}")
    repo = BaseRepository(Contract, db)
    contract = await repo.update(contract_id, tenant_id, status=status)
    if not contract:
        raise NotFoundError("Contract not found")
    return success_response(_serialize_contract(contract), "Status updated")


@router.patch("/{contract_id}")
async def update_contract(
    contract_id: UUID, payload: ContractUpdate,
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    repo = BaseRepository(Contract, db)
    contract = await repo.update(contract_id, tenant_id, **payload.model_dump(exclude_none=True))
    if not contract:
        raise NotFoundError("Contract not found")
    return success_response(_serialize_contract(contract), "Contract updated")


@router.delete("/{contract_id}", status_code=204)
async def delete_contract(contract_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    repo = BaseRepository(Contract, db)
    if not await repo.soft_delete(contract_id, tenant_id):
        raise NotFoundError("Contract not found")


@router.post("/{contract_id}/renew")
async def renew_contract(contract_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    """Extend end_date by renewal_period_months."""
    from datetime import timezone
    try:
        from dateutil.relativedelta import relativedelta
    except ImportError:
        from app.core.exceptions import BadRequestError
        raise BadRequestError("dateutil not installed")
    repo = BaseRepository(Contract, db)
    contract = await repo.get_by_id(contract_id, tenant_id)
    if not contract:
        raise NotFoundError("Contract not found")
    new_end = (contract.end_date or datetime.now(timezone.utc)) + relativedelta(months=contract.renewal_period_months)
    updated = await repo.update(contract_id, tenant_id, status=ContractStatus.ACTIVE, end_date=new_end, next_renewal_date=new_end)
    return success_response(_serialize_contract(updated), "Contract renewed")


@router.post("/{contract_id}/engagement-letter")
async def generate_engagement_letter(
    contract_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
    signatory_name: Optional[str] = None,
):
    from sqlalchemy import select
    from app.models.client import Client
    repo = BaseRepository(Contract, db)
    contract = await repo.get_by_id(contract_id, tenant_id)
    if not contract:
        raise NotFoundError("Contract not found")
    client = (await db.execute(select(Client).where(Client.id == contract.client_id))).scalar_one_or_none()
    return success_response({
        "contract_id": str(contract.id),
        "contract_number": contract.contract_number,
        "client_name": client.display_name if client else "Unknown",
        "scope_of_work": contract.scope_of_work,
        "value": float(contract.value) if contract.value else None,
        "start_date": contract.start_date.isoformat() if contract.start_date else None,
        "end_date": contract.end_date.isoformat() if contract.end_date else None,
        "signatory_name": signatory_name,
    }, "Engagement letter data")


@router.post("/{contract_id}/generate-invoice")
async def generate_invoice_from_contract(
    contract_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    """Generate an invoice from a retainer contract based on billing_frequency."""
    from sqlalchemy import select, func
    from app.models.billing import Invoice, InvoiceStatus
    from datetime import datetime, timezone, timedelta
    from decimal import Decimal

    repo = BaseRepository(Contract, db)
    contract = await repo.get_by_id(contract_id, tenant_id)
    if not contract:
        raise NotFoundError("Contract not found")
    if contract.status != ContractStatus.ACTIVE:
        from app.core.exceptions import BadRequestError
        raise BadRequestError("Only active contracts can generate invoices")

    amount = contract.retainer_amount or contract.value or Decimal("0")
    count = (await db.execute(select(func.count()).select_from(Invoice).where(Invoice.tenant_id == tenant_id))).scalar_one()
    now = datetime.now(timezone.utc)
    invoice = Invoice(
        tenant_id=tenant_id,
        invoice_number=f"INV-{str(count + 1).zfill(5)}",
        client_id=contract.client_id,
        status=InvoiceStatus.DRAFT,
        subtotal=amount,
        tax_amount=Decimal("0"),
        discount_amount=Decimal("0"),
        total_amount=amount,
        paid_amount=Decimal("0"),
        currency="INR",
        issue_date=now,
        due_date=now + timedelta(days=30),
        notes=f"Auto-generated from retainer: {contract.title} ({contract.contract_number})",
    )
    db.add(invoice)
    await db.flush()
    return success_response({"invoice_id": str(invoice.id), "invoice_number": invoice.invoice_number}, "Invoice generated")


@router.post("/{contract_id}/generate-tasks")
async def generate_tasks_from_contract(
    contract_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    """Generate tasks from a retainer contract's scope of work."""
    import json
    from app.models.task import Task, TaskStatus, TaskPriority
    from datetime import datetime, timezone, timedelta

    repo = BaseRepository(Contract, db)
    contract = await repo.get_by_id(contract_id, tenant_id)
    if not contract:
        raise NotFoundError("Contract not found")

    services = []
    if contract.services_included:
        try:
            services = json.loads(contract.services_included)
        except Exception:
            services = [contract.services_included]

    if not services:
        services = [contract.title]

    now = datetime.now(timezone.utc)
    created = []
    for service in services:
        task = Task(
            tenant_id=tenant_id,
            title=service,
            description=f"From retainer: {contract.title}",
            status=TaskStatus.TODO,
            priority=TaskPriority.MEDIUM,
            client_id=contract.client_id,
            assigned_to=contract.assigned_to,
            created_by=current_user.id,
            due_date=contract.end_date or (now + timedelta(days=30)),
        )
        db.add(task)
        created.append(service)
    await db.flush()
    return success_response({"created_count": len(created), "tasks": created}, "Tasks generated from contract")


# ── Retainer Pause / Resume (Gap #4) ─────────────────────────────────────────

@router.post("/{contract_id}/pause")
async def pause_retainer(
    contract_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    """Pause an active retainer contract."""
    from sqlalchemy import select
    from app.core.exceptions import BadRequestError

    stmt = select(Contract).where(
        Contract.id == contract_id,
        Contract.tenant_id == tenant_id,
        Contract.is_deleted == False,
    )
    contract = (await db.execute(stmt)).scalar_one_or_none()
    if not contract:
        raise NotFoundError("Contract not found")
    if contract.status != ContractStatus.ACTIVE:
        raise BadRequestError("Only active contracts can be paused")
    contract.status = ContractStatus.PAUSED
    await db.flush()
    return success_response(_serialize_contract(contract), "Retainer paused")


@router.post("/{contract_id}/resume")
async def resume_retainer(
    contract_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    """Resume a paused retainer contract."""
    from sqlalchemy import select
    from app.core.exceptions import BadRequestError

    stmt = select(Contract).where(
        Contract.id == contract_id,
        Contract.tenant_id == tenant_id,
        Contract.is_deleted == False,
    )
    contract = (await db.execute(stmt)).scalar_one_or_none()
    if not contract:
        raise NotFoundError("Contract not found")
    if contract.status != ContractStatus.PAUSED:
        raise BadRequestError("Only paused contracts can be resumed")
    contract.status = ContractStatus.ACTIVE
    await db.flush()
    return success_response(_serialize_contract(contract), "Retainer resumed")
