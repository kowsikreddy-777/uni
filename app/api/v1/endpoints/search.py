"""
Global search endpoint — ILIKE-based partial match across all entities.
"""
from typing import Annotated, Optional
from fastapi import APIRouter, Depends, Query

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.utils.response import success_response
from app.services.document import _file_type_from_mime

router = APIRouter()
StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]


@router.get("")
async def global_search(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    q: str = Query(..., min_length=1, description="Search keyword"),
    type: Optional[str] = Query("all", description="Filter: clients | tasks | invoices | contracts | documents | all"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """
    Global search across clients, tasks, invoices, contracts, and documents using ILIKE.
    For SUPER_ADMIN: searches across ALL tenants (platform-wide).
    For other roles: searches within their own tenant only.
    """
    from sqlalchemy import select, or_
    from app.models.client import Client
    from app.models.task import Task
    from app.models.billing import Invoice
    from app.models.contract import Contract
    from app.models.document import Document

    is_super_admin = current_user.role == "super_admin"
    offset = (page - 1) * page_size
    results: dict = {}
    keyword = f"%{q}%"

    def base_filter(model, extra_filters):
        """Build WHERE clause — tenant-scoped for normal users, platform-wide for super admin."""
        conditions = [model.is_deleted == False, *extra_filters]
        if not is_super_admin:
            conditions.insert(0, model.tenant_id == tenant_id)
        return conditions

    if type in ("clients", "all"):
        stmt = (
            select(Client)
            .where(*base_filter(Client, [
                or_(
                    Client.display_name.ilike(keyword),
                    Client.email.ilike(keyword),
                    Client.pan.ilike(keyword),
                    Client.gstin.ilike(keyword),
                    Client.phone.ilike(keyword),
                )
            ]))
            .offset(offset).limit(page_size)
        )
        clients = (await db.execute(stmt)).scalars().all()
        results["clients"] = [{
            "id": str(c.id), "display_name": c.display_name,
            "email": c.email,
            "client_type": c.client_type.value if hasattr(c.client_type, "value") else c.client_type,
            "status": c.status.value if hasattr(c.status, "value") else c.status,
        } for c in clients]

    if type in ("tasks", "all"):
        stmt = (
            select(Task)
            .where(*base_filter(Task, [
                or_(Task.title.ilike(keyword), Task.description.ilike(keyword), Task.tags.ilike(keyword))
            ]))
            .offset(offset).limit(page_size)
        )
        tasks = (await db.execute(stmt)).scalars().all()
        results["tasks"] = [{
            "id": str(t.id), "title": t.title,
            "status": t.status.lower() if isinstance(t.status, str) else t.status.value.lower(),
            "priority": t.priority.lower() if isinstance(t.priority, str) else t.priority.value.lower(),
            "due_date": t.due_date.isoformat() if t.due_date else None,
        } for t in tasks]

    if type in ("invoices", "all"):
        stmt = (
            select(Invoice)
            .where(*base_filter(Invoice, [
                or_(Invoice.invoice_number.ilike(keyword), Invoice.notes.ilike(keyword))
            ]))
            .offset(offset).limit(page_size)
        )
        invoices = (await db.execute(stmt)).scalars().all()
        results["invoices"] = [{
            "id": str(inv.id), "invoice_number": inv.invoice_number,
            "status": inv.status.value if hasattr(inv.status, "value") else inv.status,
            "total_amount": float(inv.total_amount),
            "due_date": inv.due_date.isoformat() if inv.due_date else None,
        } for inv in invoices]

    if type in ("contracts", "all"):
        stmt = (
            select(Contract)
            .where(*base_filter(Contract, [
                or_(Contract.title.ilike(keyword), Contract.contract_number.ilike(keyword))
            ]))
            .offset(offset).limit(page_size)
        )
        contracts = (await db.execute(stmt)).scalars().all()
        results["contracts"] = [{
            "id": str(c.id), "title": c.title, "contract_number": c.contract_number,
            "status": c.status.value if hasattr(c.status, "value") else c.status,
            "contract_type": c.contract_type.value if hasattr(c.contract_type, "value") else c.contract_type,
        } for c in contracts]

    if type in ("documents", "all"):
        stmt = (
            select(Document)
            .where(*base_filter(Document, [
                or_(Document.name.ilike(keyword), Document.folder.ilike(keyword))
            ]))
            .offset(offset).limit(page_size)
        )
        docs = (await db.execute(stmt)).scalars().all()
        results["documents"] = [{
            "id": str(d.id), "name": d.name, "folder": d.folder,
            "file_type": _file_type_from_mime(d.mime_type),
            "created_at": d.created_at.isoformat() if d.created_at else None,
        } for d in docs]

    total = sum(len(v) for v in results.values())
    return success_response({"query": q, "type": type, "total": total, **results}, f"Search results for '{q}'")
