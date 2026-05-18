from uuid import UUID
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.schemas.billing import InvoiceCreate, InvoiceUpdate, InvoiceResponse, InvoiceListResponse
from app.services.billing import BillingService

router = APIRouter()
AdminOrAbove = Annotated[User, Depends(has_role(Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]
StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]


# ── Stats (MUST be before /{id} routes) ──────────────────────────────────────
@router.get("/stats")
async def get_billing_stats(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = BillingService(db)
    return await svc.get_stats(tenant_id=tenant_id)


# ── Invoices ──────────────────────────────────────────────────────────────────
@router.get("/invoices")
async def list_invoices(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    status: str | None = None, client_id: UUID | None = None,
    search: str | None = None,
):
    svc = BillingService(db)
    return await svc.list_invoices(
        tenant_id=tenant_id, page=page, page_size=page_size,
        status=status, client_id=client_id, search=search,
    )


@router.post("/invoices", response_model=InvoiceResponse, status_code=201)
async def create_invoice(payload: InvoiceCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    svc = BillingService(db)
    return await svc.create_invoice(tenant_id=tenant_id, payload=payload, created_by=current_user.id)


@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice(invoice_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = BillingService(db)
    return await svc.get_invoice(invoice_id=invoice_id, tenant_id=tenant_id)


@router.patch("/invoices/{invoice_id}", response_model=InvoiceResponse)
async def update_invoice(invoice_id: UUID, payload: InvoiceUpdate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    svc = BillingService(db)
    return await svc.update_invoice(invoice_id=invoice_id, tenant_id=tenant_id, payload=payload)


@router.delete("/invoices/{invoice_id}", status_code=204)
async def delete_invoice(invoice_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.billing import Invoice, InvoiceStatus
    from app.core.exceptions import NotFoundError, BadRequestError
    stmt = select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == tenant_id, Invoice.is_deleted == False)
    invoice = (await db.execute(stmt)).scalar_one_or_none()
    if not invoice:
        raise NotFoundError("Invoice not found")
    if invoice.status == InvoiceStatus.PAID:
        raise BadRequestError("Cannot delete a paid invoice")
    invoice.is_deleted = True
    await db.flush()


@router.post("/invoices/{invoice_id}/send")
async def send_invoice(invoice_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    svc = BillingService(db)
    return await svc.send_invoice(invoice_id=invoice_id, tenant_id=tenant_id)


@router.post("/invoices/{invoice_id}/approve")
async def approve_invoice(invoice_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.billing import Invoice, InvoiceStatus
    from app.core.exceptions import NotFoundError, BadRequestError
    from app.utils.response import success_response
    stmt = select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == tenant_id, Invoice.is_deleted == False)
    invoice = (await db.execute(stmt)).scalar_one_or_none()
    if not invoice:
        raise NotFoundError("Invoice not found")
    if invoice.status != InvoiceStatus.DRAFT:
        raise BadRequestError(f"Invoice is already '{invoice.status}' — only DRAFT can be approved")
    invoice.status = InvoiceStatus.SENT
    await db.flush()

    # Fire automated comm trigger — notify client that invoice is issued (best-effort)
    if invoice.client_id:
        try:
            from app.workers.tasks import send_automated_comm_triggers
            send_automated_comm_triggers.apply_async(
                kwargs={
                    "event": "invoice_sent",
                    "tenant_id": str(tenant_id),
                    "client_id": str(invoice.client_id),
                    "resource_type": "invoice",
                    "resource_id": str(invoice.id),
                    "extra": {
                        "invoice_number": invoice.invoice_number,
                        "amount": str(invoice.total_amount),
                        "due_date": invoice.due_date.strftime("%d %b %Y") if invoice.due_date else "—",
                    },
                },
                ignore_result=True,
            )
        except Exception:
            pass  # Celery/Redis unavailable — non-critical, don't fail the request

    return success_response({"invoice_id": str(invoice.id), "status": invoice.status.value if hasattr(invoice.status, "value") else invoice.status}, "Invoice approved")


@router.post("/invoices/{invoice_id}/payment-link")
async def create_payment_link(invoice_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    svc = BillingService(db)
    return await svc.create_payment_link(invoice_id=invoice_id, tenant_id=tenant_id)


@router.get("/invoices/{invoice_id}/pdf")
async def download_invoice_pdf(invoice_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.billing import Invoice, InvoiceLineItem
    from app.models.client import Client
    from app.models.tenant import Tenant
    from app.core.exceptions import NotFoundError
    from app.utils.pdf import generate_invoice_pdf
    from fastapi.responses import Response

    stmt = select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == tenant_id, Invoice.is_deleted == False)
    invoice = (await db.execute(stmt)).scalar_one_or_none()
    if not invoice:
        raise NotFoundError("Invoice not found")

    client = (await db.execute(select(Client).where(Client.id == invoice.client_id))).scalar_one_or_none()
    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id))).scalar_one_or_none()
    line_items = (await db.execute(select(InvoiceLineItem).where(InvoiceLineItem.invoice_id == invoice_id))).scalars().all()

    pdf_bytes = generate_invoice_pdf(
        invoice={
            "invoice_number": invoice.invoice_number,
            "status": invoice.status.value if hasattr(invoice.status, "value") else invoice.status,
            "issue_date": invoice.issue_date.strftime("%d %b %Y") if invoice.issue_date else "",
            "due_date": invoice.due_date.strftime("%d %b %Y") if invoice.due_date else "N/A",
            "subtotal": float(invoice.subtotal),
            "tax_amount": float(invoice.tax_amount),
            "discount_amount": float(invoice.discount_amount),
            "total_amount": float(invoice.total_amount),
            "paid_amount": float(invoice.paid_amount),
            "currency": invoice.currency,
            "notes": invoice.notes,
            "terms": invoice.terms,
        },
        line_items=[{
            "description": li.description,
            "quantity": float(li.quantity),
            "unit_price": float(li.unit_price),
            "tax_rate": float(li.tax_rate),
            "amount": float(li.amount),
        } for li in line_items],
        tenant={
            "name": tenant.name if tenant else "",
            "email": getattr(tenant, "email", ""),
            "phone": getattr(tenant, "phone", ""),
            "address": getattr(tenant, "address", ""),
            "gstin": getattr(tenant, "gstin", ""),
        },
        client={
            "display_name": client.display_name if client else "Unknown",
            "email": client.email if client else "",
            "phone": client.phone if client else "",
            "address": client.address if client else "",
            "gstin": client.gstin if client else "",
            "pan": client.pan if client else "",
        },
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="invoice-{invoice.invoice_number}.pdf"'},
    )


@router.get("/invoices/{invoice_id}/line-items")
async def get_invoice_line_items(invoice_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.billing import Invoice, InvoiceLineItem
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response
    stmt = select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == tenant_id, Invoice.is_deleted == False)
    invoice = (await db.execute(stmt)).scalar_one_or_none()
    if not invoice:
        raise NotFoundError("Invoice not found")
    li_stmt = select(InvoiceLineItem).where(InvoiceLineItem.invoice_id == invoice_id)
    items = (await db.execute(li_stmt)).scalars().all()
    return success_response([{
        "id": str(i.id), "description": i.description, "quantity": float(i.quantity),
        "unit_price": float(i.unit_price), "tax_rate": float(i.tax_rate), "amount": float(i.amount),
    } for i in items])


@router.post("/invoices/{invoice_id}/recurring")
async def setup_recurring_invoice(
    invoice_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
    recurrence_rule: str = "monthly", enabled: bool = True,
):
    from sqlalchemy import select
    from app.models.billing import Invoice
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response
    stmt = select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == tenant_id, Invoice.is_deleted == False)
    invoice = (await db.execute(stmt)).scalar_one_or_none()
    if not invoice:
        raise NotFoundError("Invoice not found")
    invoice.is_recurring = enabled
    invoice.recurrence_rule = recurrence_rule if enabled else None
    await db.flush()
    return success_response({"is_recurring": invoice.is_recurring, "recurrence_rule": invoice.recurrence_rule}, "Updated")


# ── Payments ──────────────────────────────────────────────────────────────────
@router.get("/payments")
async def list_payments(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    invoice_id: UUID | None = None,
):
    svc = BillingService(db)
    return await svc.list_payments(tenant_id=tenant_id, page=page, page_size=page_size, invoice_id=invoice_id)


class RecordPaymentPayload(BaseModel):
    invoice_id: UUID
    amount: float
    payment_method: str = "bank_transfer"
    notes: str | None = None


@router.post("/payments", status_code=201)
async def record_payment(
    payload: RecordPaymentPayload,
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    svc = BillingService(db)
    return await svc.record_payment(
        tenant_id=tenant_id, invoice_id=payload.invoice_id,
        amount=payload.amount, payment_method=payload.payment_method, notes=payload.notes,
    )


@router.get("/receipts")
async def list_receipts(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    from sqlalchemy import select, func
    from app.models.billing import Receipt, Payment, Invoice
    from app.models.client import Client
    from app.utils.response import success_response

    stmt = select(Receipt).where(Receipt.tenant_id == tenant_id, Receipt.is_deleted == False)
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    stmt = stmt.order_by(Receipt.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    receipts = (await db.execute(stmt)).scalars().all()

    inv_ids = list({r.invoice_id for r in receipts})
    inv_map: dict = {}
    if inv_ids:
        for row in (await db.execute(select(Invoice.id, Invoice.invoice_number).where(Invoice.id.in_(inv_ids)))).all():
            inv_map[str(row.id)] = row.invoice_number

    client_ids = list({r.client_id for r in receipts})
    client_map: dict = {}
    if client_ids:
        for row in (await db.execute(select(Client.id, Client.display_name).where(Client.id.in_(client_ids)))).all():
            client_map[str(row.id)] = row.display_name

    items = [{
        "id": str(r.id),
        "receipt_number": r.receipt_number,
        "invoice_number": inv_map.get(str(r.invoice_id), ""),
        "client_name": client_map.get(str(r.client_id), "Unknown"),
        "amount": float(r.amount),
        "currency": r.currency,
        "issued_at": r.issued_at.isoformat() if r.issued_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in receipts]
    return success_response({"items": items, "total": total})


@router.post("/payments/{payment_id}/receipt", status_code=201)
async def generate_receipt(payment_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = BillingService(db)
    return await svc.generate_receipt(payment_id=payment_id, tenant_id=tenant_id)


@router.get("/payments/{payment_id}/receipt")
async def get_receipt(payment_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.billing import Receipt, Payment, Invoice
    from app.models.client import Client
    from app.models.tenant import Tenant
    from app.core.exceptions import NotFoundError
    from app.utils.pdf import generate_receipt_pdf
    from fastapi.responses import Response

    receipt = (await db.execute(select(Receipt).where(Receipt.payment_id == payment_id, Receipt.is_deleted == False))).scalar_one_or_none()
    if not receipt:
        raise NotFoundError("Receipt not found")

    payment = (await db.execute(select(Payment).where(Payment.id == receipt.payment_id))).scalar_one_or_none()
    invoice = (await db.execute(select(Invoice).where(Invoice.id == receipt.invoice_id))).scalar_one_or_none()
    client = (await db.execute(select(Client).where(Client.id == receipt.client_id))).scalar_one_or_none()
    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id))).scalar_one_or_none()

    pdf_bytes = generate_receipt_pdf(
        receipt={
            "receipt_number": receipt.receipt_number,
            "issued_at": receipt.issued_at.strftime("%d %b %Y %H:%M") if receipt.issued_at else "",
            "amount": float(receipt.amount),
            "currency": receipt.currency,
        },
        payment={
            "payment_method": payment.payment_method or "bank_transfer" if payment else "bank_transfer",
        },
        invoice={
            "invoice_number": invoice.invoice_number if invoice else "",
        },
        tenant={"name": tenant.name if tenant else ""},
        client={"display_name": client.display_name if client else "Unknown"},
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="receipt-{receipt.receipt_number}.pdf"'},
    )


# ── Expenses ──────────────────────────────────────────────────────────────────
from app.schemas.billing import (
    ExpenseCreate, ExpenseUpdate, ExpenseResponse, ExpenseListResponse,
    CreditNoteCreate, CreditNoteResponse, CreditNoteListResponse,
)


@router.get("/expenses", response_model=ExpenseListResponse)
async def list_expenses(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    client_id: UUID | None = None,
):
    svc = BillingService(db)
    return await svc.list_expenses_all(tenant_id=tenant_id, page=page, page_size=page_size, client_id=client_id)


@router.post("/expenses", response_model=ExpenseResponse, status_code=201)
async def create_expense(payload: ExpenseCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = BillingService(db)
    return await svc.create_expense(tenant_id=tenant_id, payload=payload, incurred_by=current_user.id)


@router.patch("/expenses/{expense_id}", response_model=ExpenseResponse)
async def update_expense(expense_id: UUID, payload: ExpenseUpdate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = BillingService(db)
    return await svc.update_expense(expense_id=expense_id, tenant_id=tenant_id, payload=payload)


@router.delete("/expenses/{expense_id}", status_code=204)
async def delete_expense(expense_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    svc = BillingService(db)
    await svc.delete_expense(expense_id=expense_id, tenant_id=tenant_id)


# ── Credit Notes ──────────────────────────────────────────────────────────────
@router.get("/credit-notes", response_model=CreditNoteListResponse)
async def list_credit_notes(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    client_id: UUID | None = None,
):
    svc = BillingService(db)
    return await svc.list_credit_notes(tenant_id=tenant_id, page=page, page_size=page_size, client_id=client_id)


@router.post("/credit-notes", response_model=CreditNoteResponse, status_code=201)
async def create_credit_note(payload: CreditNoteCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    svc = BillingService(db)
    return await svc.create_credit_note(tenant_id=tenant_id, payload=payload)


# ── Consolidated Billing ──────────────────────────────────────────────────────
from app.schemas.billing import ConsolidateInvoicesRequest


@router.post("/invoices/consolidate", response_model=InvoiceResponse)
async def consolidate_invoices(
    payload: ConsolidateInvoicesRequest,
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    svc = BillingService(db)
    return await svc.consolidate_invoices(
        tenant_id=tenant_id, client_id=payload.client_id,
        invoice_ids=payload.invoice_ids, created_by=current_user.id,
    )


# ── Payment Reminders ─────────────────────────────────────────────────────────
@router.post("/payment-reminders/trigger")
async def trigger_payment_reminders(db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    try:
        from app.workers.tasks import send_payment_reminders
        send_payment_reminders.apply_async(ignore_result=True)
    except Exception:
        pass
    return {"success": True, "message": "Payment reminders queued", "data": None}


# ── Billing Entities ──────────────────────────────────────────────────────────

@router.get("/billing-entities")
async def list_billing_entities(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.billing import BillingEntity
    from app.utils.response import success_response
    stmt = select(BillingEntity).where(BillingEntity.tenant_id == tenant_id, BillingEntity.is_deleted == False)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(e.id), "name": e.name, "gstin": e.gstin, "address": e.address,
        "city": e.city, "state": e.state, "email": e.email, "phone": e.phone,
        "is_default": e.is_default, "bank_name": e.bank_name,
        "bank_account": e.bank_account, "bank_ifsc": e.bank_ifsc,
    } for e in items])


class BillingEntityCreate(BaseModel):
    name: str
    gstin: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    email: str | None = None
    phone: str | None = None
    is_default: bool = False
    bank_name: str | None = None
    bank_account: str | None = None
    bank_ifsc: str | None = None


@router.post("/billing-entities", status_code=201)
async def create_billing_entity(payload: BillingEntityCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.billing import BillingEntity
    from app.utils.response import success_response
    if payload.is_default:
        # Unset existing default
        existing = (await db.execute(select(BillingEntity).where(
            BillingEntity.tenant_id == tenant_id, BillingEntity.is_default == True, BillingEntity.is_deleted == False
        ))).scalars().all()
        for e in existing:
            e.is_default = False
    entity = BillingEntity(tenant_id=tenant_id, **payload.model_dump())
    db.add(entity)
    await db.flush()
    return success_response({"id": str(entity.id), "name": entity.name}, "Billing entity created")


@router.patch("/billing-entities/{entity_id}")
async def update_billing_entity(entity_id: UUID, payload: BillingEntityCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.billing import BillingEntity
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response
    stmt = select(BillingEntity).where(BillingEntity.id == entity_id, BillingEntity.tenant_id == tenant_id, BillingEntity.is_deleted == False)
    entity = (await db.execute(stmt)).scalar_one_or_none()
    if not entity:
        raise NotFoundError("Billing entity not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(entity, k, v)
    await db.flush()
    return success_response({"id": str(entity.id)}, "Updated")


@router.delete("/billing-entities/{entity_id}", status_code=204)
async def delete_billing_entity(entity_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.billing import BillingEntity
    from app.core.exceptions import NotFoundError
    stmt = select(BillingEntity).where(BillingEntity.id == entity_id, BillingEntity.tenant_id == tenant_id, BillingEntity.is_deleted == False)
    entity = (await db.execute(stmt)).scalar_one_or_none()
    if not entity:
        raise NotFoundError("Billing entity not found")
    entity.is_deleted = True
    await db.flush()


# ── Proforma / Quotation ──────────────────────────────────────────────────────

class ProformaCreate(BaseModel):
    client_id: UUID
    line_items: list
    notes: str | None = None
    valid_until: str | None = None


@router.get("/proformas")
async def list_proformas(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    client_id: UUID | None = None, status: str | None = None,
):
    from sqlalchemy import select, func
    from app.models.billing import Proforma
    from app.models.client import Client
    from app.utils.response import success_response
    stmt = select(Proforma).where(Proforma.tenant_id == tenant_id, Proforma.is_deleted == False)
    if client_id:
        stmt = stmt.where(Proforma.client_id == client_id)
    if status:
        stmt = stmt.where(Proforma.status == status)
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    stmt = stmt.order_by(Proforma.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(stmt)).scalars().all()
    client_ids = {p.client_id for p in items}
    client_map: dict = {}
    if client_ids:
        for row in (await db.execute(select(Client.id, Client.display_name).where(Client.id.in_(client_ids)))).all():
            client_map[str(row.id)] = row.display_name
    return success_response({"items": [{
        "id": str(p.id), "proforma_number": p.proforma_number,
        "client_id": str(p.client_id), "client_name": client_map.get(str(p.client_id), ""),
        "status": p.status.value if hasattr(p.status, "value") else p.status, "total_amount": float(p.total_amount),
        "issue_date": p.issue_date.isoformat() if p.issue_date else None,
        "valid_until": p.valid_until.isoformat() if p.valid_until else None,
    } for p in items], "total": total})


@router.post("/proformas", status_code=201)
async def create_proforma(payload: ProformaCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select, func
    from app.models.billing import Proforma
    from app.utils.response import success_response
    from datetime import datetime, timezone
    from decimal import Decimal
    count = (await db.execute(select(func.count()).select_from(Proforma).where(Proforma.tenant_id == tenant_id))).scalar_one()
    subtotal = sum(float(li.get("amount", 0)) for li in (payload.line_items or []))
    tax = sum(float(li.get("amount", 0)) * float(li.get("tax_rate", 0)) / 100 for li in (payload.line_items or []))
    proforma = Proforma(
        tenant_id=tenant_id,
        proforma_number=f"PRO-{str(count + 1).zfill(5)}",
        client_id=payload.client_id,
        line_items=payload.line_items,
        subtotal=Decimal(str(subtotal)),
        tax_amount=Decimal(str(tax)),
        total_amount=Decimal(str(subtotal + tax)),
        issue_date=datetime.now(timezone.utc),
        valid_until=datetime.fromisoformat(payload.valid_until) if payload.valid_until else None,
        notes=payload.notes,
        created_by=current_user.id,
    )
    db.add(proforma)
    await db.flush()
    return success_response({"id": str(proforma.id), "proforma_number": proforma.proforma_number}, "Proforma created")


@router.post("/proformas/{proforma_id}/accept")
async def accept_proforma(proforma_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.billing import Proforma, ProformaStatus
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response
    stmt = select(Proforma).where(Proforma.id == proforma_id, Proforma.tenant_id == tenant_id, Proforma.is_deleted == False)
    proforma = (await db.execute(stmt)).scalar_one_or_none()
    if not proforma:
        raise NotFoundError("Proforma not found")
    proforma.status = ProformaStatus.ACCEPTED
    await db.flush()
    return success_response({"status": proforma.status.value if hasattr(proforma.status, "value") else proforma.status}, "Proforma accepted")


@router.post("/proformas/{proforma_id}/reject")
async def reject_proforma(proforma_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.billing import Proforma, ProformaStatus
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response
    stmt = select(Proforma).where(Proforma.id == proforma_id, Proforma.tenant_id == tenant_id, Proforma.is_deleted == False)
    proforma = (await db.execute(stmt)).scalar_one_or_none()
    if not proforma:
        raise NotFoundError("Proforma not found")
    proforma.status = ProformaStatus.REJECTED
    await db.flush()
    return success_response({"status": proforma.status.value if hasattr(proforma.status, "value") else proforma.status}, "Proforma rejected")


@router.post("/proformas/{proforma_id}/convert")
async def convert_proforma_to_invoice(proforma_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    """Convert accepted proforma to a real invoice."""
    from sqlalchemy import select, func
    from app.models.billing import Proforma, ProformaStatus, Invoice, InvoiceStatus
    from app.core.exceptions import NotFoundError, BadRequestError
    from app.utils.response import success_response
    from datetime import datetime, timezone
    stmt = select(Proforma).where(Proforma.id == proforma_id, Proforma.tenant_id == tenant_id, Proforma.is_deleted == False)
    proforma = (await db.execute(stmt)).scalar_one_or_none()
    if not proforma:
        raise NotFoundError("Proforma not found")
    if proforma.status not in (ProformaStatus.ACCEPTED, ProformaStatus.SENT):
        raise BadRequestError("Only accepted/sent proformas can be converted")
    count = (await db.execute(select(func.count()).select_from(Invoice).where(Invoice.tenant_id == tenant_id))).scalar_one()
    invoice = Invoice(
        tenant_id=tenant_id,
        invoice_number=f"INV-{str(count + 1).zfill(5)}",
        client_id=proforma.client_id,
        status=InvoiceStatus.DRAFT,
        subtotal=proforma.subtotal,
        tax_amount=proforma.tax_amount,
        total_amount=proforma.total_amount,
        paid_amount=0,
        currency=proforma.currency,
        issue_date=datetime.now(timezone.utc),
        notes=proforma.notes,
    )
    db.add(invoice)
    await db.flush()
    proforma.status = ProformaStatus.CONVERTED
    proforma.converted_invoice_id = invoice.id
    await db.flush()
    return success_response({"invoice_id": str(invoice.id), "invoice_number": invoice.invoice_number}, "Converted to invoice")


# ── Payment Reminder Config ───────────────────────────────────────────────────

@router.get("/payment-reminders/config")
async def list_reminder_configs(db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.billing import PaymentReminderConfig
    from app.utils.response import success_response
    stmt = select(PaymentReminderConfig).where(PaymentReminderConfig.tenant_id == tenant_id, PaymentReminderConfig.is_deleted == False)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(c.id), "name": c.name, "interval_days": c.interval_days,
        "channel": c.channel, "message_template": c.message_template,
        "is_active": c.is_active, "send_payment_link": c.send_payment_link,
    } for c in items])


class ReminderConfigCreate(BaseModel):
    name: str = "Default Reminder"
    interval_days: int = 7
    channel: str = "email"
    message_template: str | None = None
    is_active: bool = True
    send_payment_link: bool = True


@router.post("/payment-reminders/config", status_code=201)
async def create_reminder_config(payload: ReminderConfigCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from app.models.billing import PaymentReminderConfig
    from app.utils.response import success_response
    config = PaymentReminderConfig(tenant_id=tenant_id, **payload.model_dump())
    db.add(config)
    await db.flush()
    return success_response({"id": str(config.id)}, "Reminder config created")


@router.patch("/payment-reminders/config/{config_id}")
async def update_reminder_config(config_id: UUID, payload: ReminderConfigCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.billing import PaymentReminderConfig
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response
    stmt = select(PaymentReminderConfig).where(PaymentReminderConfig.id == config_id, PaymentReminderConfig.tenant_id == tenant_id, PaymentReminderConfig.is_deleted == False)
    config = (await db.execute(stmt)).scalar_one_or_none()
    if not config:
        raise NotFoundError("Config not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(config, k, v)
    await db.flush()
    return success_response({"id": str(config.id)}, "Updated")


# ── Tally XML Export ──────────────────────────────────────────────────────────

@router.get("/tally-export")
async def tally_export(
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
    from_date: str | None = None, to_date: str | None = None,
):
    from sqlalchemy import select
    from app.models.billing import Invoice, InvoiceLineItem, InvoiceStatus
    from app.models.client import Client
    from app.models.tenant import Tenant
    from app.integrations.tally import generate_tally_xml
    from app.core.exceptions import NotFoundError
    from fastapi.responses import Response
    from datetime import datetime

    stmt = select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.is_deleted == False)
    if from_date:
        stmt = stmt.where(Invoice.issue_date >= datetime.fromisoformat(from_date))
    if to_date:
        stmt = stmt.where(Invoice.issue_date <= datetime.fromisoformat(to_date))
    invoices = (await db.execute(stmt)).scalars().all()

    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id))).scalar_one_or_none()
    client_ids = {inv.client_id for inv in invoices}
    clients_map: dict = {}
    if client_ids:
        for row in (await db.execute(select(Client).where(Client.id.in_(client_ids)))).scalars().all():
            clients_map[str(row.id)] = row

    xml_content = generate_tally_xml(
        tenant=tenant,
        invoices=invoices,
        clients_map=clients_map,
    )
    return Response(
        content=xml_content,
        media_type="application/xml",
        headers={"Content-Disposition": "attachment; filename=tally-export.xml"},
    )


# ── Client Ledger ─────────────────────────────────────────────────────────────

@router.get("/ledger/{client_id}")
async def get_client_ledger(
    client_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    from_date: str | None = None, to_date: str | None = None,
    date_from: str | None = None, date_to: str | None = None,
):
    svc = BillingService(db)
    return await svc.get_client_ledger(
        tenant_id=tenant_id, client_id=client_id,
        from_date=from_date or date_from,
        to_date=to_date or date_to,
    )
