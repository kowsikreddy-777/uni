"""
Client Portal endpoints.
Email/password login, dashboard, billing, tasks, documents, compliance, communications.
Designed for both web portal and mobile Client App.
"""
from uuid import UUID
from typing import Annotated, Optional
from fastapi import APIRouter, Depends, Query, UploadFile
from pydantic import BaseModel, field_validator

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.utils.response import success_response
from app.core.exceptions import NotFoundError, ForbiddenError, UnauthorizedError

router = APIRouter()
ClientOnly = Annotated[User, Depends(has_role(Role.CLIENT))]
AnyUser = Annotated[User, Depends(get_current_user)]


# ── Portal Auth ───────────────────────────────────────────────────────────────

class PortalLoginRequest(BaseModel):
    email: str
    password: str
    tenant_id: str

    @field_validator('tenant_id', 'email', mode='before')
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v


@router.post("/auth/login")
async def portal_login(payload: PortalLoginRequest, db: DBSession):
    """
    Client portal email+password login.
    Only users with role='client' and portal_enabled=True on their linked Client record can log in.
    """
    import traceback as _tb
    from sqlalchemy import select
    from app.repositories.user import UserRepository
    from app.repositories.auth import RefreshTokenRepository
    from app.core.security import verify_password, create_access_token, create_refresh_token
    from app.models.client import Client
    from app.core.config import settings
    from datetime import datetime, timezone, timedelta
    from app.core.logging import logger

    try:
        repo = UserRepository(db)
        user = await repo.get_by_email(payload.email, payload.tenant_id)

        if not user or not verify_password(payload.password, user.hashed_password or ""):
            raise UnauthorizedError("Invalid email or password")

        if not user.is_active:
            raise UnauthorizedError("Account is inactive")

        if user.role != "client":
            raise UnauthorizedError("This login is for clients only")

        # Verify portal is enabled for this client
        import uuid as _uuid
        try:
            tenant_uuid = _uuid.UUID(payload.tenant_id.strip())
        except ValueError:
            raise UnauthorizedError("Invalid tenant ID")

        stmt = select(Client).where(
            Client.portal_user_id == user.id,
            Client.tenant_id == tenant_uuid,
            Client.is_deleted == False,
            Client.portal_enabled == True,
        )
        client = (await db.execute(stmt)).scalar_one_or_none()
        if not client:
            raise UnauthorizedError("Portal access is not enabled for this account")

        access_token = create_access_token(user.id, str(user.tenant_id), user.role)
        refresh_token = create_refresh_token(user.id, str(user.tenant_id))

        rt_repo = RefreshTokenRepository(db)
        await rt_repo.store(
            user_id=user.id,
            token=refresh_token,
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            tenant_id=user.tenant_id,
        )

        # Safely serialize enum fields
        client_type_val = client.client_type.value if hasattr(client.client_type, 'value') else str(client.client_type)
        status_val = client.status.value if hasattr(client.status, 'value') else str(client.status)
        role_val = user.role.value if hasattr(user.role, 'value') else str(user.role)

        return success_response({
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "role": role_val,
            "tenant_id": str(user.tenant_id),
            "user": {
                "id": str(user.id),
                "full_name": user.full_name,
                "email": user.email,
                "role": role_val,
            },
            "client": {
                "id": str(client.id),
                "display_name": client.display_name,
                "client_type": client_type_val,
                "status": status_val,
            },
        }, "Login successful")

    except (UnauthorizedError, NotFoundError, ForbiddenError):
        raise
    except Exception as exc:
        logger.error(f"portal_login UNEXPECTED ERROR: {type(exc).__name__}: {exc}\n{_tb.format_exc()}")
        raise


# ── Portal OTP Auth ───────────────────────────────────────────────────────────

class PortalOtpRequest(BaseModel):
    email: str
    tenant_id: str

    @field_validator('tenant_id', 'email', mode='before')
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v


class PortalOtpVerify(BaseModel):
    email: str
    otp: str
    tenant_id: str

    @field_validator('tenant_id', 'email', 'otp', mode='before')
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v


@router.get("/auth/me")
async def portal_me(db: DBSession, tenant_id: TenantID, current_user: ClientOnly):
    """Get current portal user profile + linked client info."""
    from sqlalchemy import select
    from app.models.client import Client

    stmt = select(Client).where(
        Client.portal_user_id == current_user.id,
        Client.tenant_id == tenant_id,
        Client.is_deleted == False,
    )
    client = (await db.execute(stmt)).scalar_one_or_none()

    return success_response({
        "user": {
            "id": str(current_user.id),
            "full_name": current_user.full_name,
            "email": current_user.email,
            "role": current_user.role,
        },
        "client": {
            "id": str(client.id),
            "display_name": client.display_name,
            "client_type": str(client.client_type),
            "status": str(client.status),
        } if client else None,
    })


@router.get("/dashboard")
async def client_dashboard(db: DBSession, tenant_id: TenantID, current_user: ClientOnly):
    """
    Client portal dashboard.
    Returns outstanding dues, active tasks, pending invoices, total paid, recent tasks, recent documents.
    """
    from sqlalchemy import select, func
    from app.models.billing import Invoice, InvoiceStatus, Payment, PaymentStatus
    from app.models.task import Task
    from app.models.document import Document
    from app.models.client import Client

    # Find client record linked to this portal user
    stmt = select(Client).where(
        Client.portal_user_id == current_user.id,
        Client.tenant_id == tenant_id,
        Client.is_deleted == False,
    )
    result = await db.execute(stmt)
    client = result.scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    # Outstanding dues + pending invoice count
    inv_stmt = select(
        func.coalesce(func.sum(Invoice.total_amount - Invoice.paid_amount), 0).label("outstanding"),
        func.count(Invoice.id).label("unpaid_count"),
    ).where(
        Invoice.client_id == client.id,
        Invoice.status.in_([InvoiceStatus.SENT, InvoiceStatus.OVERDUE, InvoiceStatus.PARTIALLY_PAID]),
        Invoice.is_deleted == False,
    )
    inv_result = (await db.execute(inv_stmt)).one()

    # Total paid (sum of successful payments)
    paid_stmt = select(
        func.coalesce(func.sum(Payment.amount), 0).label("total_paid")
    ).where(
        Payment.client_id == client.id,
        Payment.status == PaymentStatus.SUCCESS,
        Payment.is_deleted == False,
    )
    paid_result = (await db.execute(paid_stmt)).one()

    # Active tasks count
    active_task_stmt = select(func.count(Task.id)).where(
        Task.client_id == client.id,
        Task.status.in_(["TODO", "IN_PROGRESS", "IN_REVIEW"]),
        Task.is_deleted == False,
    )
    active_tasks = (await db.execute(active_task_stmt)).scalar_one()

    # Recent tasks
    task_stmt = select(Task).where(
        Task.client_id == client.id,
        Task.is_deleted == False,
    ).order_by(Task.created_at.desc()).limit(5)
    tasks = (await db.execute(task_stmt)).scalars().all()

    # Recent documents
    doc_stmt = select(Document).where(
        Document.client_id == client.id,
        Document.is_client_visible == True,
        Document.is_deleted == False,
    ).order_by(Document.created_at.desc()).limit(5)
    docs = (await db.execute(doc_stmt)).scalars().all()

    return success_response({
        "client_id": str(client.id),
        "client_name": client.display_name,
        "outstanding_amount": float(inv_result.outstanding or 0),
        "unpaid_invoices": inv_result.unpaid_count,
        "pending_invoices": inv_result.unpaid_count,
        "active_tasks": active_tasks,
        "total_paid": float(paid_result.total_paid or 0),
        "recent_tasks": [{"id": str(t.id), "title": t.title, "status": t.status.lower() if isinstance(t.status, str) else t.status.value.lower(), "due_date": t.due_date.isoformat() if t.due_date else None} for t in tasks],
        "recent_documents": [{"id": str(d.id), "name": d.name, "created_at": d.created_at.isoformat()} for d in docs],
    })


@router.get("/invoices")
async def client_invoices(
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    """Client portal — view own invoices."""
    from sqlalchemy import select
    from app.models.billing import Invoice
    from app.models.client import Client

    stmt = select(Client).where(Client.portal_user_id == current_user.id, Client.tenant_id == tenant_id, Client.is_deleted == False)
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    inv_stmt = select(Invoice).where(
        Invoice.client_id == client.id,
        Invoice.is_deleted == False,
    ).order_by(Invoice.issue_date.desc()).offset((page - 1) * page_size).limit(page_size)
    invoices = (await db.execute(inv_stmt)).scalars().all()

    return success_response({
        "items": [{"id": str(i.id), "invoice_number": i.invoice_number, "total_amount": float(i.total_amount), "paid_amount": float(i.paid_amount), "status": i.status, "issue_date": i.issue_date.isoformat(), "due_date": i.due_date.isoformat() if i.due_date else None} for i in invoices],
        "page": page, "page_size": page_size,
    })


@router.get("/ledger")
async def client_ledger(db: DBSession, tenant_id: TenantID, current_user: ClientOnly):
    """Client portal — full transaction and payment history (ledger view)."""
    from sqlalchemy import select, union_all
    from app.models.billing import Invoice, Payment, PaymentStatus
    from app.models.client import Client
    from datetime import datetime

    stmt = select(Client).where(Client.portal_user_id == current_user.id, Client.tenant_id == tenant_id, Client.is_deleted == False)
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    # Get all invoices (debit entries)
    inv_stmt = select(Invoice).where(
        Invoice.client_id == client.id,
        Invoice.is_deleted == False,
    ).order_by(Invoice.issue_date.desc())
    invoices = (await db.execute(inv_stmt)).scalars().all()

    # Get all successful payments (credit entries)
    pay_stmt = select(Payment).where(
        Payment.client_id == client.id,
        Payment.status == PaymentStatus.SUCCESS,
        Payment.is_deleted == False,
    ).order_by(Payment.paid_at.desc())
    payments = (await db.execute(pay_stmt)).scalars().all()

    # Build ledger entries
    ledger = []
    
    # Add invoices as debit entries
    for inv in invoices:
        ledger.append({
            "date": inv.issue_date.isoformat(),
            "description": f"Invoice {inv.invoice_number}",
            "debit": float(inv.total_amount),
            "credit": None,
            "type": "invoice",
            "ref_id": str(inv.id),
        })
    
    # Add payments as credit entries
    for pay in payments:
        ledger.append({
            "date": (pay.paid_at or pay.created_at).isoformat(),
            "description": f"Payment received - {pay.payment_method or 'Online'}",
            "debit": None,
            "credit": float(pay.amount),
            "type": "payment",
            "ref_id": str(pay.id),
        })
    
    # Sort by date descending
    ledger.sort(key=lambda x: x["date"], reverse=True)
    
    # Calculate running balance (starting from oldest)
    balance = 0.0
    for entry in reversed(ledger):
        if entry["debit"]:
            balance += entry["debit"]
        if entry["credit"]:
            balance -= entry["credit"]
        entry["balance"] = balance
    
    # Reverse back to show newest first
    ledger.reverse()

    return success_response({
        "client_id": str(client.id),
        "transactions": ledger,
    })


@router.get("/tasks")
async def client_tasks(db: DBSession, tenant_id: TenantID, current_user: ClientOnly):
    """Client portal — view task status for own tasks."""
    from sqlalchemy import select
    from app.models.task import Task
    from app.models.client import Client

    stmt = select(Client).where(Client.portal_user_id == current_user.id, Client.tenant_id == tenant_id, Client.is_deleted == False)
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    task_stmt = select(Task).where(Task.client_id == client.id, Task.is_deleted == False).order_by(Task.due_date.asc())
    tasks = (await db.execute(task_stmt)).scalars().all()

    return success_response([
        {
            "id": str(t.id), "title": t.title,
            "status": t.status.lower() if isinstance(t.status, str) else t.status.value.lower(),
            "priority": t.priority.lower() if isinstance(t.priority, str) else t.priority.value.lower(),
            "due_date": t.due_date.isoformat() if t.due_date else None,
        }
        for t in tasks
    ])


@router.get("/documents")
async def client_documents(db: DBSession, tenant_id: TenantID, current_user: ClientOnly):
    """Client portal — view shared documents."""
    from sqlalchemy import select
    from app.models.document import Document
    from app.models.client import Client

    stmt = select(Client).where(Client.portal_user_id == current_user.id, Client.tenant_id == tenant_id, Client.is_deleted == False)
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    doc_stmt = select(Document).where(
        Document.client_id == client.id,
        Document.is_client_visible == True,
        Document.is_deleted == False,
    ).order_by(Document.created_at.desc())
    docs = (await db.execute(doc_stmt)).scalars().all()

    return success_response([
        {"id": str(d.id), "name": d.name, "folder": d.folder, "mime_type": d.mime_type, "file_size": d.file_size, "created_at": d.created_at.isoformat()}
        for d in docs
    ])


@router.post("/invoices/{invoice_id}/pay")
async def pay_invoice(invoice_id: UUID, db: DBSession, tenant_id: TenantID, current_user: ClientOnly):
    """Client portal — generate Razorpay payment link for an invoice."""
    from app.services.billing import BillingService
    svc = BillingService(db)
    return await svc.create_payment_link(invoice_id=invoice_id, tenant_id=tenant_id)


@router.post("/documents/upload")
async def portal_upload_document(
    file: UploadFile,
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
    folder: str | None = None,
):
    """
    Client portal — upload required documents.
    SOW Client Mobile App: 'upload required docs'.
    """
    from sqlalchemy import select
    from app.models.client import Client
    from app.services.document import DocumentService

    stmt = select(Client).where(
        Client.portal_user_id == current_user.id,
        Client.tenant_id == tenant_id,
        Client.is_deleted == False,
    )
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    svc = DocumentService(db)
    doc = await svc.upload(
        tenant_id=tenant_id,
        file=file,
        uploaded_by=current_user.id,
        client_id=client.id,
        folder=folder or "client-uploads",
        is_client_visible=True,
    )
    return success_response({"document_id": doc["id"], "name": doc["name"], "version": doc["version"]})


@router.get("/credit-notes")
async def client_credit_notes(
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    """Client portal — view own credit notes. SOW Client Mobile App: 'view credit notes'."""
    from sqlalchemy import select
    from app.models.billing import CreditNote
    from app.models.client import Client

    stmt = select(Client).where(Client.portal_user_id == current_user.id, Client.tenant_id == tenant_id, Client.is_deleted == False)
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    cn_stmt = select(CreditNote).where(
        CreditNote.client_id == client.id,
        CreditNote.is_deleted == False,
    ).order_by(CreditNote.issue_date.desc()).offset((page - 1) * page_size).limit(page_size)
    notes = (await db.execute(cn_stmt)).scalars().all()

    return success_response({
        "items": [
            {
                "id": str(cn.id),
                "credit_note_number": cn.credit_note_number,
                "amount": float(cn.amount),
                "reason": cn.reason,
                "issue_date": cn.issue_date.isoformat(),
                "is_applied": cn.is_applied,
            }
            for cn in notes
        ],
        "page": page, "page_size": page_size,
    })


@router.get("/receipts")
async def client_receipts(
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    """Client portal — view payment receipts. SOW: 'pay via UPI with instant receipt'."""
    from sqlalchemy import select
    from app.models.billing import Receipt
    from app.models.client import Client

    stmt = select(Client).where(Client.portal_user_id == current_user.id, Client.tenant_id == tenant_id, Client.is_deleted == False)
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    r_stmt = select(Receipt).where(
        Receipt.client_id == client.id,
        Receipt.is_deleted == False,
    ).order_by(Receipt.issued_at.desc()).offset((page - 1) * page_size).limit(page_size)
    receipts = (await db.execute(r_stmt)).scalars().all()

    return success_response({
        "items": [
            {
                "id": str(r.id),
                "receipt_number": r.receipt_number,
                "amount": float(r.amount),
                "currency": r.currency,
                "issued_at": r.issued_at.isoformat(),
                "pdf_url": r.pdf_url,
            }
            for r in receipts
        ],
        "page": page, "page_size": page_size,
    })


@router.get("/compliance")
async def client_compliance(db: DBSession, tenant_id: TenantID, current_user: ClientOnly):
    """Client portal — view compliance items for this client."""
    from sqlalchemy import select
    from app.models.compliance import ComplianceCalendar
    from app.models.client import Client

    stmt = select(Client).where(
        Client.portal_user_id == current_user.id,
        Client.tenant_id == tenant_id,
        Client.is_deleted == False,
    )
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    comp_stmt = select(ComplianceCalendar).where(
        ComplianceCalendar.client_id == client.id,
        ComplianceCalendar.tenant_id == tenant_id,
        ComplianceCalendar.is_deleted == False,
    ).order_by(ComplianceCalendar.due_date.asc())
    items = (await db.execute(comp_stmt)).scalars().all()

    return success_response([
        {
            "id": str(c.id),
            "title": c.title,
            "form_type": c.form_type,
            "frequency": c.frequency,
            "due_date": c.due_date.isoformat(),
            "status": c.status,
            "auto_task_generated": c.auto_task_generated,
        }
        for c in items
    ])


@router.get("/communications")
async def client_communications(
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    """Client portal — view communication history (emails, SMS, WhatsApp)."""
    from sqlalchemy import select
    from app.models.communication import CommunicationLog
    from app.models.client import Client

    stmt = select(Client).where(
        Client.portal_user_id == current_user.id,
        Client.tenant_id == tenant_id,
        Client.is_deleted == False,
    )
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    log_stmt = select(CommunicationLog).where(
        CommunicationLog.recipient_client_id == client.id,
        CommunicationLog.tenant_id == tenant_id,
        CommunicationLog.is_deleted == False,
    ).order_by(CommunicationLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    logs = (await db.execute(log_stmt)).scalars().all()

    return success_response({
        "items": [
            {
                "id": str(l.id),
                "channel": l.channel,
                "subject": l.subject,
                "body": l.body[:200] + "..." if l.body and len(l.body) > 200 else l.body,
                "status": l.status,
                "sent_at": l.sent_at.isoformat() if l.sent_at else l.created_at.isoformat(),
            }
            for l in logs
        ],
        "page": page,
        "page_size": page_size,
    })


@router.get("/documents/{doc_id}/download")
async def portal_download_document(
    doc_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
):
    """Client portal — download a shared document."""
    from sqlalchemy import select
    from app.models.document import Document
    from app.models.client import Client
    from fastapi.responses import FileResponse
    import os

    stmt = select(Client).where(
        Client.portal_user_id == current_user.id,
        Client.tenant_id == tenant_id,
        Client.is_deleted == False,
    )
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    doc_stmt = select(Document).where(
        Document.id == doc_id,
        Document.client_id == client.id,
        Document.is_client_visible == True,
        Document.is_deleted == False,
    )
    doc = (await db.execute(doc_stmt)).scalar_one_or_none()
    if not doc:
        raise NotFoundError("Document not found or not accessible")

    if os.path.exists(doc.file_path):
        return FileResponse(
            path=doc.file_path,
            filename=doc.original_filename,
            media_type=doc.mime_type or "application/octet-stream",
        )
    return success_response({"url": doc.file_path}, "Document URL")


# ── Payment: Create Razorpay Order ────────────────────────────────────────────

class CreateOrderRequest(BaseModel):
    invoice_id: str


@router.post("/payments/create-order")
async def portal_create_payment_order(
    payload: CreateOrderRequest,
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
):
    """
    Client portal — create Razorpay payment order for an invoice.
    Returns order_id + key_id for frontend Razorpay checkout.
    """
    from sqlalchemy import select
    from app.models.billing import Invoice, Payment, PaymentStatus
    from app.models.client import Client
    from app.integrations.razorpay import RazorpayClient
    from app.core.config import settings
    import uuid as _uuid

    # Verify client owns this invoice
    stmt = select(Client).where(
        Client.portal_user_id == current_user.id,
        Client.tenant_id == tenant_id,
        Client.is_deleted == False,
    )
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    inv_stmt = select(Invoice).where(
        Invoice.id == payload.invoice_id,
        Invoice.client_id == client.id,
        Invoice.is_deleted == False,
    )
    invoice = (await db.execute(inv_stmt)).scalar_one_or_none()
    if not invoice:
        raise NotFoundError("Invoice not found")

    outstanding = float(invoice.total_amount) - float(invoice.paid_amount)
    if outstanding <= 0:
        raise NotFoundError("Invoice is already fully paid")

    # Create Razorpay order (amount in paise)
    rzp = RazorpayClient()
    order = await rzp.create_order(
        amount=int(outstanding * 100),
        currency=invoice.currency or "INR",
        receipt=str(invoice.invoice_number),
    )

    # Create pending Payment record
    payment = Payment(
        id=_uuid.uuid4(),
        tenant_id=tenant_id,
        invoice_id=invoice.id,
        client_id=client.id,
        amount=outstanding,
        currency=invoice.currency or "INR",
        status=PaymentStatus.PENDING,
        gateway="razorpay",
        gateway_order_id=order.get("id"),
    )
    db.add(payment)
    await db.commit()

    return success_response({
        "order_id": order.get("id"),
        "amount": int(outstanding * 100),
        "currency": invoice.currency or "INR",
        "payment_id": str(payment.id),
        "invoice_number": invoice.invoice_number,
        "key_id": settings.RAZORPAY_KEY_ID,
    }, "Payment order created")


class VerifyPaymentRequest(BaseModel):
    payment_id: str          # our DB payment UUID
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


@router.post("/payments/verify")
async def portal_verify_payment(
    payload: VerifyPaymentRequest,
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
):
    """
    Client portal — verify Razorpay payment signature and mark invoice paid.
    """
    from sqlalchemy import select
    from app.models.billing import Invoice, Payment, PaymentStatus, InvoiceStatus, Receipt
    from app.models.client import Client
    from app.integrations.razorpay import RazorpayClient
    from app.models.communication import Notification, ClientActivityLog
    from datetime import datetime, timezone
    import uuid as _uuid

    stmt = select(Payment).where(
        Payment.id == payload.payment_id,
        Payment.tenant_id == tenant_id,
        Payment.is_deleted == False,
    )
    payment = (await db.execute(stmt)).scalar_one_or_none()
    if not payment:
        raise NotFoundError("Payment record not found")

    # Verify signature
    rzp = RazorpayClient()
    is_valid = await rzp.verify_payment(
        payload.razorpay_order_id,
        payload.razorpay_payment_id,
        payload.razorpay_signature,
    )

    now = datetime.now(timezone.utc)

    if not is_valid:
        payment.status = PaymentStatus.FAILED
        await db.commit()
        return success_response({"verified": False}, "Payment verification failed")

    # Update payment
    payment.status = PaymentStatus.SUCCESS
    payment.gateway_payment_id = payload.razorpay_payment_id
    payment.gateway_signature = payload.razorpay_signature
    payment.paid_at = now

    # Update invoice
    inv_stmt = select(Invoice).where(Invoice.id == payment.invoice_id)
    invoice = (await db.execute(inv_stmt)).scalar_one_or_none()
    if invoice:
        invoice.paid_amount = float(invoice.paid_amount) + float(payment.amount)
        if float(invoice.paid_amount) >= float(invoice.total_amount):
            invoice.status = InvoiceStatus.PAID
            invoice.paid_date = now
        else:
            invoice.status = InvoiceStatus.PARTIALLY_PAID

    # Generate receipt
    receipt_num = f"RCP-{now.strftime('%Y%m%d')}-{str(_uuid.uuid4())[:6].upper()}"
    receipt = Receipt(
        id=_uuid.uuid4(),
        tenant_id=tenant_id,
        receipt_number=receipt_num,
        payment_id=payment.id,
        invoice_id=payment.invoice_id,
        client_id=payment.client_id,
        amount=payment.amount,
        currency=payment.currency,
        issued_at=now,
    )
    db.add(receipt)

    # Create notification for client
    notif = Notification(
        id=_uuid.uuid4(),
        tenant_id=tenant_id,
        user_id=current_user.id,
        title="Payment Successful",
        body=f"Your payment of ₹{float(payment.amount):,.0f} has been received. Receipt: {receipt_num}",
        notification_type="payment_success",
        related_resource_type="payment",
        related_resource_id=str(payment.id),
    )
    db.add(notif)

    # Activity log
    log = ClientActivityLog(
        id=_uuid.uuid4(),
        tenant_id=tenant_id,
        client_id=payment.client_id,
        user_id=current_user.id,
        action="payment_completed",
        resource_type="invoice",
        resource_id=str(payment.invoice_id),
    )
    db.add(log)

    await db.commit()

    # Fire automated comm trigger — notify client of payment receipt (best-effort)
    try:
        from app.workers.tasks import send_automated_comm_triggers
        send_automated_comm_triggers.apply_async(
            kwargs={
                "event": "payment_received",
                "tenant_id": str(tenant_id),
                "client_id": str(payment.client_id),
                "resource_type": "payment",
                "resource_id": str(payment.id),
                "extra": {
                    "amount": f"{float(payment.amount):,.0f}",
                    "receipt_number": receipt_num,
                },
            },
            ignore_result=True,
        )
    except Exception:
        pass

    return success_response({
        "verified": True,
        "receipt_number": receipt_num,
        "amount": float(payment.amount),
        "invoice_status": invoice.status if invoice else None,
    }, "Payment verified successfully")


# ── Notifications ─────────────────────────────────────────────────────────────

@router.get("/notifications")
async def portal_get_notifications(
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
    unread_only: bool = Query(False),
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=50),
):
    """Client portal — get notifications."""
    from sqlalchemy import select, func
    from app.models.communication import Notification

    stmt = select(Notification).where(
        Notification.user_id == current_user.id,
        Notification.tenant_id == tenant_id,
        Notification.is_deleted == False,
    )
    if unread_only:
        stmt = stmt.where(Notification.is_read == False)

    count_stmt = select(func.count()).select_from(Notification).where(
        Notification.user_id == current_user.id,
        Notification.tenant_id == tenant_id,
        Notification.is_deleted == False,
        Notification.is_read == False,
    )
    unread_count = (await db.execute(count_stmt)).scalar_one()

    stmt = stmt.order_by(Notification.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(stmt)).scalars().all()

    return success_response({
        "items": [{
            "id": str(n.id),
            "title": n.title,
            "body": n.body,
            "notification_type": n.notification_type,
            "is_read": n.is_read,
            "related_resource_type": n.related_resource_type,
            "related_resource_id": n.related_resource_id,
            "created_at": n.created_at.isoformat(),
        } for n in items],
        "unread_count": unread_count,
        "page": page,
        "page_size": page_size,
    })


@router.patch("/notifications/read-all")
async def portal_mark_all_notifications_read(
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
):
    """Mark all notifications as read."""
    from sqlalchemy import update
    from app.models.communication import Notification
    from datetime import datetime, timezone

    await db.execute(
        update(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.tenant_id == tenant_id,
            Notification.is_read == False,
        )
        .values(is_read=True, read_at=datetime.now(timezone.utc))
    )
    await db.commit()
    return success_response(None, "All notifications marked as read")


@router.patch("/notifications/{notif_id}/read")
async def portal_mark_notification_read(
    notif_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
):
    """Mark a single notification as read."""
    from sqlalchemy import select
    from app.models.communication import Notification
    from datetime import datetime, timezone

    stmt = select(Notification).where(
        Notification.id == notif_id,
        Notification.user_id == current_user.id,
        Notification.tenant_id == tenant_id,
    )
    notif = (await db.execute(stmt)).scalar_one_or_none()
    if not notif:
        raise NotFoundError("Notification not found")
    notif.is_read = True
    notif.read_at = datetime.now(timezone.utc)
    await db.commit()
    return success_response({"id": str(notif.id), "is_read": True})


# ── Chat: Message History ─────────────────────────────────────────────────────

@router.get("/chat/messages")
async def portal_chat_history(
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100),
):
    """Client portal — get chat message history."""
    from sqlalchemy import select
    from app.models.communication import ChatMessage
    from app.models.client import Client

    stmt = select(Client).where(
        Client.portal_user_id == current_user.id,
        Client.tenant_id == tenant_id,
        Client.is_deleted == False,
    )
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    msg_stmt = select(ChatMessage).where(
        ChatMessage.client_id == client.id,
        ChatMessage.tenant_id == tenant_id,
        ChatMessage.is_deleted == False,
    ).order_by(ChatMessage.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    messages = (await db.execute(msg_stmt)).scalars().all()

    # Mark client messages as read
    from sqlalchemy import update
    await db.execute(
        update(ChatMessage)
        .where(
            ChatMessage.client_id == client.id,
            ChatMessage.sender_type == "admin",
            ChatMessage.is_read == False,
        )
        .values(is_read=True)
    )
    await db.commit()

    return success_response({
        "client_id": str(client.id),
        "items": [{
            "id": str(m.id),
            "sender_type": m.sender_type,
            "sender_id": str(m.sender_id),
            "message": m.message,
            "is_read": m.is_read,
            "created_at": m.created_at.isoformat(),
        } for m in reversed(messages)],
        "page": page,
        "page_size": page_size,
    })


class SendMessageRequest(BaseModel):
    message: str


@router.post("/chat/send")
async def portal_send_message(
    payload: SendMessageRequest,
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
):
    """Client portal — send a chat message (HTTP fallback when WebSocket unavailable)."""
    from sqlalchemy import select
    from app.models.communication import ChatMessage
    from app.models.client import Client
    import uuid as _uuid

    stmt = select(Client).where(
        Client.portal_user_id == current_user.id,
        Client.tenant_id == tenant_id,
        Client.is_deleted == False,
    )
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    msg = ChatMessage(
        id=_uuid.uuid4(),
        tenant_id=tenant_id,
        client_id=client.id,
        sender_type="client",
        sender_id=current_user.id,
        message=payload.message.strip(),
    )
    db.add(msg)
    await db.commit()

    return success_response({
        "id": str(msg.id),
        "sender_type": "client",
        "message": msg.message,
        "created_at": msg.created_at.isoformat(),
    }, "Message sent")


# ── Activity Log ──────────────────────────────────────────────────────────────

@router.get("/activity")
async def portal_activity_log(
    db: DBSession, tenant_id: TenantID, current_user: ClientOnly,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=50),
):
    """Client portal — recent activity log."""
    from sqlalchemy import select
    from app.models.communication import ClientActivityLog
    from app.models.client import Client

    stmt = select(Client).where(
        Client.portal_user_id == current_user.id,
        Client.tenant_id == tenant_id,
        Client.is_deleted == False,
    )
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise NotFoundError("Client profile not found")

    log_stmt = select(ClientActivityLog).where(
        ClientActivityLog.client_id == client.id,
        ClientActivityLog.tenant_id == tenant_id,
        ClientActivityLog.is_deleted == False,
    ).order_by(ClientActivityLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    logs = (await db.execute(log_stmt)).scalars().all()

    return success_response({
        "items": [{
            "id": str(l.id),
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "created_at": l.created_at.isoformat(),
        } for l in logs],
        "page": page,
        "page_size": page_size,
    })


# ── Public Firm Page (no auth) ────────────────────────────────────────────────

@router.get("/firm-page/{slug}")
async def get_firm_page(slug: str, db: DBSession):
    """
    Public endpoint — returns the firm's public-facing profile page data.
    Used by the Website Builder preview and public firm URL.
    No authentication required.
    """
    from sqlalchemy import select
    from app.models.tenant import Tenant

    stmt = select(Tenant).where(Tenant.slug == slug, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Firm not found")

    # Parse services list and white-label config from TenantWebsite if available
    import json as _json
    services: list = []
    terms: str = ""
    privacy_policy: str = ""
    tagline: str = ""
    about_text: str = ""
    contact_info: dict = {}
    is_published: bool = False
    hero_image_url: str | None = None
    try:
        from app.models.tenant import TenantWebsite
        ws_stmt = select(TenantWebsite).where(
            TenantWebsite.tenant_id == tenant.id,
            TenantWebsite.is_deleted == False,
        )
        tw = (await db.execute(ws_stmt)).scalar_one_or_none()
        if tw:
            if tw.services_list:
                services = _json.loads(tw.services_list) if isinstance(tw.services_list, str) else tw.services_list
            terms = tw.terms_conditions or ""
            privacy_policy = tw.privacy_policy or ""
            tagline = tw.tagline or ""
            about_text = tw.about_text or ""
            hero_image_url = tw.hero_image_url
            is_published = tw.is_published or False
            if tw.contact_info:
                contact_info = _json.loads(tw.contact_info) if isinstance(tw.contact_info, str) else tw.contact_info
    except Exception:
        pass

    return success_response({
        "slug": tenant.slug,
        "name": tenant.name,
        "logo_url": tenant.logo_url,
        "primary_color": tenant.primary_color,
        "industry": str(tenant.industry) if tenant.industry else None,
        "contact_email": tenant.contact_email,
        "contact_phone": tenant.contact_phone,
        "tagline": tagline,
        "about_text": about_text,
        "services": services,
        "terms": terms,
        "privacy_policy": privacy_policy,
        "contact_info": contact_info,
        "hero_image_url": hero_image_url,
        "is_published": is_published,
    })


# ── OTP Login (Gap #2) ────────────────────────────────────────────────────────

class SendOTPRequest(BaseModel):
    email: str
    tenant_id: str

    @field_validator('tenant_id', 'email', mode='before')
    @classmethod
    def strip_ws(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v


class VerifyOTPRequest(BaseModel):
    email: str
    tenant_id: str
    otp: str

    @field_validator('tenant_id', 'email', 'otp', mode='before')
    @classmethod
    def strip_ws(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v


@router.post("/auth/send-otp")
async def portal_send_otp(payload: SendOTPRequest, db: DBSession):
    """
    Step 1 of OTP-only portal login.
    Generates a 6-digit OTP, stores it in Redis with 10-min TTL, sends via SMS.
    """
    import random
    import uuid as _uuid
    from sqlalchemy import select
    from app.models.client import Client
    from app.repositories.user import UserRepository
    from app.services.notification import NotificationService
    from app.db.redis import get_redis
    from app.core.logging import logger
    from app.core.config import settings
    from datetime import datetime, timezone

    try:
        tenant_uuid = _uuid.UUID(payload.tenant_id)
    except ValueError:
        raise UnauthorizedError("Invalid tenant ID")

    repo = UserRepository(db)
    user = await repo.get_by_email(payload.email, payload.tenant_id)
    if not user or user.role != "client":
        # Return success anyway to avoid email enumeration
        return success_response({"sent": True}, "OTP sent if account exists")

    stmt = select(Client).where(
        Client.portal_user_id == user.id,
        Client.tenant_id == tenant_uuid,
        Client.is_deleted == False,
        Client.portal_enabled == True,
    )
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        return success_response({"sent": True}, "OTP sent if account exists")

    otp = str(random.randint(100000, 999999))
    cache_key = f"portal_otp:{payload.tenant_id}:{payload.email}"

    try:
        r = await get_redis()
        if r:
            await r.setex(cache_key, 600, otp)  # 10 min TTL
    except Exception as e:
        logger.warning(f"Redis unavailable for OTP storage: {e}")
        # Fallback: store in PasswordResetToken table (temporary, cleared on verify)
        from app.repositories.auth import PasswordResetTokenRepository
        from datetime import timedelta
        prt_repo = PasswordResetTokenRepository(db)
        await prt_repo.store(user.id, otp, datetime.now(timezone.utc) + timedelta(minutes=10))

    # Send OTP via SMS if phone available, else email
    notif = NotificationService()
    if user.phone:
        try:
            await notif.send_sms(user.phone, f"Your portal login OTP is {otp}. Valid for 10 minutes.")
        except Exception as e:
            logger.warning(f"SMS OTP send failed: {e}")
    try:
        await notif.send_email(
            user.email,
            "Your Portal Login OTP",
            f"<p>Your one-time password is: <strong>{otp}</strong></p><p>Valid for 10 minutes.</p>",
        )
    except Exception as e:
        logger.warning(f"Email OTP send failed: {e}")

    return success_response({"sent": True}, "OTP sent to registered email/phone") if settings.MSG91_API_KEY or settings.SMTP_HOST else success_response({
        "sent": True,
        "dev_otp": otp,
        "dev_note": "⚠️ OTP shown only because no SMS/email provider is configured. Remove in production.",
    }, "OTP sent to registered email/phone")


@router.post("/auth/verify-otp")
async def portal_verify_otp(payload: VerifyOTPRequest, db: DBSession):
    """
    Step 2 of OTP-only portal login.
    Validates OTP from Redis, returns JWT tokens on success.
    """
    import uuid as _uuid
    from sqlalchemy import select
    from app.repositories.user import UserRepository
    from app.repositories.auth import RefreshTokenRepository
    from app.core.security import create_access_token, create_refresh_token
    from app.models.client import Client
    from app.core.config import settings
    from app.db.redis import get_redis
    from datetime import datetime, timezone, timedelta
    from app.core.logging import logger

    try:
        tenant_uuid = _uuid.UUID(payload.tenant_id)
    except ValueError:
        raise UnauthorizedError("Invalid tenant ID")

    repo = UserRepository(db)
    user = await repo.get_by_email(payload.email, payload.tenant_id)
    if not user or user.role != "client":
        raise UnauthorizedError("Invalid OTP")

    # Verify OTP from Redis
    cache_key = f"portal_otp:{payload.tenant_id}:{payload.email}"
    stored_otp = None
    try:
        r = await get_redis()
        if r:
            stored_otp = await r.get(cache_key)
            if stored_otp:
                stored_otp = stored_otp.decode() if isinstance(stored_otp, bytes) else stored_otp
    except Exception as e:
        logger.warning(f"Redis unavailable for OTP verify: {e}")
        # Fallback: check PasswordResetToken table
        from app.repositories.auth import PasswordResetTokenRepository
        prt_repo = PasswordResetTokenRepository(db)
        prt = await prt_repo.get_valid(payload.otp)
        stored_otp = payload.otp if (prt and str(prt.user_id) == str(user.id)) else None

    if not stored_otp or stored_otp != payload.otp:
        raise UnauthorizedError("Invalid or expired OTP")

    # Invalidate OTP
    try:
        r = await get_redis()
        if r:
            await r.delete(cache_key)
    except Exception:
        pass

    stmt = select(Client).where(
        Client.portal_user_id == user.id,
        Client.tenant_id == tenant_uuid,
        Client.is_deleted == False,
        Client.portal_enabled == True,
    )
    client = (await db.execute(stmt)).scalar_one_or_none()
    if not client:
        raise UnauthorizedError("Portal access not enabled")

    access_token = create_access_token(user.id, str(user.tenant_id), user.role)
    refresh_token = create_refresh_token(user.id, str(user.tenant_id))

    rt_repo = RefreshTokenRepository(db)
    await rt_repo.store(
        user_id=user.id,
        token=refresh_token,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        tenant_id=user.tenant_id,
    )

    role_val = user.role.value if hasattr(user.role, 'value') else str(user.role)
    client_type_val = client.client_type.value if hasattr(client.client_type, 'value') else str(client.client_type)
    status_val = client.status.value if hasattr(client.status, 'value') else str(client.status)

    return success_response({
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "role": role_val,
        "tenant_id": str(user.tenant_id),
        "user": {"id": str(user.id), "full_name": user.full_name, "email": user.email, "role": role_val},
        "client": {"id": str(client.id), "display_name": client.display_name, "client_type": client_type_val, "status": status_val},
    }, "Login successful")
