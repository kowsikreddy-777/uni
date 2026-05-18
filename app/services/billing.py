from uuid import UUID
from decimal import Decimal
from datetime import datetime, timezone
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.base import BaseRepository
from app.models.billing import Invoice, InvoiceStatus, Payment, PaymentStatus
from app.schemas.billing import InvoiceCreate, InvoiceUpdate, InvoiceResponse, InvoiceListResponse
from app.core.exceptions import NotFoundError, BadRequestError
from app.utils.response import success_response


class BillingService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.invoice_repo = BaseRepository(Invoice, db)
        self.payment_repo = BaseRepository(Payment, db)

    async def get_stats(self, tenant_id: str) -> dict:
        now = datetime.now(timezone.utc)
        overdue_stmt = select(Invoice).where(
            Invoice.tenant_id == tenant_id, Invoice.is_deleted == False,
            Invoice.status.in_([InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID]),
            Invoice.due_date < now,
        )
        for inv in (await self.db.execute(overdue_stmt)).scalars().all():
            inv.status = InvoiceStatus.OVERDUE
        await self.db.flush()

        stmt = select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.is_deleted == False)
        all_invoices = (await self.db.execute(stmt)).scalars().all()

        total_collected = sum(float(i.paid_amount) for i in all_invoices)
        pending_amount = sum(
            float(i.total_amount) - float(i.paid_amount)
            for i in all_invoices
            if i.status in (InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID, InvoiceStatus.OVERDUE)
        )
        overdue_count = sum(1 for i in all_invoices if i.status == InvoiceStatus.OVERDUE)
        return success_response({
            "total_collected": round(total_collected, 2),
            "pending_amount": round(pending_amount, 2),
            "overdue_invoices": overdue_count,
            "total_invoices": len(all_invoices),
        }, "Billing stats")

    async def list_invoices(self, tenant_id: str, page: int, page_size: int,
                            status: str | None, client_id: UUID | None, search: str | None = None) -> dict:
        from app.models.client import Client
        now = datetime.now(timezone.utc)
        overdue_stmt = select(Invoice).where(
            Invoice.tenant_id == tenant_id, Invoice.is_deleted == False,
            Invoice.status.in_([InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID]),
            Invoice.due_date < now,
        )
        for inv in (await self.db.execute(overdue_stmt)).scalars().all():
            inv.status = InvoiceStatus.OVERDUE
        await self.db.flush()

        stmt = select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.is_deleted == False)
        if status:
            stmt = stmt.where(Invoice.status == status)
        if client_id:
            stmt = stmt.where(Invoice.client_id == client_id)
        if search:
            stmt = stmt.where(Invoice.invoice_number.ilike(f"%{search}%"))

        total = (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        stmt = stmt.order_by(Invoice.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        invoices = (await self.db.execute(stmt)).scalars().all()

        client_ids = list({i.client_id for i in invoices})
        client_map: dict[str, str] = {}
        if client_ids:
            rows = (await self.db.execute(select(Client.id, Client.display_name).where(Client.id.in_(client_ids)))).all()
            client_map = {str(r.id): r.display_name for r in rows}

        items = [{
            "id": str(inv.id),
            "invoice_number": inv.invoice_number,
            "client_id": str(inv.client_id),
            "client_name": client_map.get(str(inv.client_id), "Unknown"),
            "status": inv.status.value if hasattr(inv.status, "value") else inv.status,
            "tax_amount": float(inv.tax_amount),
            "discount_amount": float(inv.discount_amount),
            "total_amount": float(inv.total_amount),
            "paid_amount": float(inv.paid_amount),
            "currency": inv.currency,
            "issue_date": inv.issue_date.isoformat() if inv.issue_date else None,
            "due_date": inv.due_date.isoformat() if inv.due_date else None,
            "paid_date": inv.paid_date.isoformat() if inv.paid_date else None,
            "notes": inv.notes,
            "is_recurring": inv.is_recurring,
            "created_at": inv.created_at.isoformat() if inv.created_at else None,
        } for inv in invoices]

        return {"items": items, "total": total, "page": page, "page_size": page_size}

    async def get_invoice(self, invoice_id: UUID, tenant_id: str) -> InvoiceResponse:
        invoice = await self.invoice_repo.get_by_id(invoice_id, tenant_id)
        if not invoice:
            raise NotFoundError("Invoice not found")
        return InvoiceResponse.model_validate(invoice)

    async def create_invoice(self, tenant_id: str, payload: InvoiceCreate, created_by: UUID) -> InvoiceResponse:
        from app.models.billing import InvoiceLineItem
        invoice_number = await self._next_invoice_number(tenant_id)
        data = payload.model_dump(exclude_none=True)
        line_items_data = data.pop("line_items", [])

        subtotal = Decimal("0")
        tax_total = Decimal("0")
        for li in line_items_data:
            qty = Decimal(str(li.get("quantity", 1)))
            price = Decimal(str(li.get("unit_price", 0)))
            tax_rate = Decimal(str(li.get("tax_rate", 0)))
            amount = qty * price
            tax = amount * tax_rate / Decimal("100")
            li["amount"] = float(amount + tax)
            subtotal += amount
            tax_total += tax

        invoice = await self.invoice_repo.create(
            tenant_id=tenant_id, invoice_number=invoice_number,
            subtotal=subtotal, tax_amount=tax_total,
            discount_amount=Decimal("0"), total_amount=subtotal + tax_total,
            paid_amount=Decimal("0"), status=InvoiceStatus.DRAFT, **data,
        )
        for li in line_items_data:
            self.db.add(InvoiceLineItem(
                invoice_id=invoice.id,
                description=li.get("description", ""),
                quantity=Decimal(str(li.get("quantity", 1))),
                unit_price=Decimal(str(li.get("unit_price", 0))),
                tax_rate=Decimal(str(li.get("tax_rate", 0))),
                amount=Decimal(str(li.get("amount", 0))),
                task_id=li.get("task_id"),
            ))
        # Mark linked tasks as billed
        task_ids = [li.get("task_id") for li in line_items_data if li.get("task_id")]
        if task_ids:
            from app.models.task import Task
            from sqlalchemy import update
            await self.db.execute(
                update(Task)
                .where(Task.id.in_(task_ids), Task.tenant_id == tenant_id)
                .values(is_unbilled=False)
            )
        await self.db.flush()
        return InvoiceResponse.model_validate(invoice)

    async def update_invoice(self, invoice_id: UUID, tenant_id: str, payload: InvoiceUpdate) -> InvoiceResponse:
        invoice = await self.invoice_repo.update(invoice_id, tenant_id, **payload.model_dump(exclude_none=True))
        if not invoice:
            raise NotFoundError("Invoice not found")
        return InvoiceResponse.model_validate(invoice)

    async def send_invoice(self, invoice_id: UUID, tenant_id: str) -> dict:
        invoice = await self.invoice_repo.get_by_id(invoice_id, tenant_id)
        if not invoice:
            raise NotFoundError("Invoice not found")
        invoice.status = InvoiceStatus.SENT
        await self.db.flush()
        return success_response({"invoice_id": str(invoice.id), "status": invoice.status.value if hasattr(invoice.status, "value") else invoice.status}, "Invoice sent")

    async def create_payment_link(self, invoice_id: UUID, tenant_id: str) -> dict:
        invoice = await self.invoice_repo.get_by_id(invoice_id, tenant_id)
        if not invoice:
            raise NotFoundError("Invoice not found")

        outstanding = float(invoice.total_amount) - float(invoice.paid_amount)
        if outstanding <= 0:
            raise BadRequestError("Invoice is already fully paid")

        from app.integrations.razorpay import RazorpayClient
        rzp = RazorpayClient(tenant_id=tenant_id)
        try:
            link = await rzp.create_payment_link(
                amount=int(outstanding * 100),  # paise
                currency=invoice.currency or "INR",
                description=f"Invoice {invoice.invoice_number}",
                reference_id=str(invoice.id),
            )
            return success_response({
                "payment_url": link.get("short_url"),
                "payment_link_id": link.get("id"),
                "amount": outstanding,
                "invoice_number": invoice.invoice_number,
            }, "Payment link created")
        except Exception:
            # Fallback: return portal payment URL
            from app.core.config import settings as app_settings
            portal_url = f"{app_settings.PORTAL_URL}/invoices"
            return success_response({
                "payment_url": portal_url,
                "amount": outstanding,
                "invoice_number": invoice.invoice_number,
            }, "Payment link (portal)")

    async def list_payments(self, tenant_id: str, page: int, page_size: int, invoice_id: UUID | None) -> dict:
        from app.models.client import Client
        stmt = select(Payment).where(Payment.tenant_id == tenant_id, Payment.is_deleted == False)
        if invoice_id:
            stmt = stmt.where(Payment.invoice_id == invoice_id)

        total = (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        stmt = stmt.order_by(Payment.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        payments = (await self.db.execute(stmt)).scalars().all()

        inv_ids = list({p.invoice_id for p in payments})
        inv_map: dict[str, dict] = {}
        if inv_ids:
            for row in (await self.db.execute(select(Invoice.id, Invoice.invoice_number, Invoice.client_id).where(Invoice.id.in_(inv_ids)))).all():
                inv_map[str(row.id)] = {"invoice_number": row.invoice_number, "client_id": str(row.client_id)}

        client_ids = list({v["client_id"] for v in inv_map.values()})
        client_map: dict[str, str] = {}
        if client_ids:
            client_map = {str(r.id): r.display_name for r in (await self.db.execute(select(Client.id, Client.display_name).where(Client.id.in_(client_ids)))).all()}

        items = []
        for p in payments:
            inv_info = inv_map.get(str(p.invoice_id), {})
            cid = inv_info.get("client_id", "")
            items.append({
                "id": str(p.id),
                "invoice_id": str(p.invoice_id),
                "invoice_number": inv_info.get("invoice_number", ""),
                "client_id": cid,
                "client_name": client_map.get(cid, "Unknown"),
                "amount": float(p.amount),
                "currency": p.currency,
                "status": p.status.value if hasattr(p.status, "value") else p.status,
                "paid_at": p.paid_at.isoformat() if p.paid_at else None,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            })
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    async def record_payment(self, tenant_id: str, invoice_id: UUID,
                             amount: float, payment_method: str, notes: str | None) -> dict:
        invoice = await self.invoice_repo.get_by_id(invoice_id, tenant_id)
        if not invoice:
            raise NotFoundError("Invoice not found")
        if invoice.status == InvoiceStatus.PAID:
            raise BadRequestError("Invoice is already fully paid")

        pay_amount = Decimal(str(amount))
        balance = invoice.total_amount - invoice.paid_amount
        if pay_amount > balance:
            raise BadRequestError(f"Payment ₹{amount} exceeds balance ₹{float(balance):.2f}")

        payment = await self.payment_repo.create(
            tenant_id=tenant_id, invoice_id=invoice_id,
            client_id=invoice.client_id, amount=pay_amount,
            currency=invoice.currency, status=PaymentStatus.SUCCESS,
            gateway="manual", payment_method=payment_method,
            paid_at=datetime.now(timezone.utc),
        )

        new_paid = invoice.paid_amount + pay_amount
        invoice.paid_amount = new_paid
        if new_paid >= invoice.total_amount:
            invoice.status = InvoiceStatus.PAID
            invoice.paid_date = datetime.now(timezone.utc)
        else:
            invoice.status = InvoiceStatus.PARTIALLY_PAID
        await self.db.flush()

        return success_response({
            "payment_id": str(payment.id),
            "invoice_number": invoice.invoice_number,
            "amount_paid": float(pay_amount),
            "total_paid": float(new_paid),
            "balance": float(invoice.total_amount - new_paid),
            "invoice_status": invoice.status.value if hasattr(invoice.status, "value") else invoice.status,
        }, "Payment recorded successfully")

    async def create_expense(self, tenant_id: str, payload, incurred_by: UUID):
        from app.models.billing import Expense
        from app.schemas.billing import ExpenseResponse
        repo = BaseRepository(Expense, self.db)
        expense = await repo.create(tenant_id=tenant_id, incurred_by=incurred_by, **payload.model_dump(exclude_none=True))
        return ExpenseResponse.model_validate(expense)

    async def list_expenses_all(self, tenant_id: str, page: int, page_size: int, client_id: UUID | None):
        from app.models.billing import Expense
        from app.schemas.billing import ExpenseResponse, ExpenseListResponse
        repo = BaseRepository(Expense, self.db)
        filters = {}
        if client_id:
            filters["client_id"] = client_id
        items, total = await repo.list(tenant_id=tenant_id, page=page, page_size=page_size, filters=filters)
        return ExpenseListResponse(items=[ExpenseResponse.model_validate(e) for e in items], total=total, page=page, page_size=page_size)

    async def update_expense(self, expense_id: UUID, tenant_id: str, payload):
        from app.models.billing import Expense
        from app.schemas.billing import ExpenseResponse
        repo = BaseRepository(Expense, self.db)
        expense = await repo.update(expense_id, tenant_id, **payload.model_dump(exclude_none=True))
        if not expense:
            raise NotFoundError("Expense not found")
        return ExpenseResponse.model_validate(expense)

    async def delete_expense(self, expense_id: UUID, tenant_id: str):
        from app.models.billing import Expense
        repo = BaseRepository(Expense, self.db)
        if not await repo.soft_delete(expense_id, tenant_id):
            raise NotFoundError("Expense not found")

    async def create_credit_note(self, tenant_id: str, payload):
        from app.models.billing import CreditNote
        from app.schemas.billing import CreditNoteResponse
        repo = BaseRepository(CreditNote, self.db)
        count = (await self.db.execute(select(func.count()).select_from(CreditNote).where(CreditNote.tenant_id == tenant_id))).scalar_one()
        cn = await repo.create(tenant_id=tenant_id, credit_note_number=f"CN-{str(count + 1).zfill(5)}", **payload.model_dump(exclude_none=True))
        return CreditNoteResponse.model_validate(cn)

    async def list_credit_notes(self, tenant_id: str, page: int, page_size: int, client_id: UUID | None):
        from app.models.billing import CreditNote
        from app.schemas.billing import CreditNoteResponse, CreditNoteListResponse
        repo = BaseRepository(CreditNote, self.db)
        filters = {}
        if client_id:
            filters["client_id"] = client_id
        items, total = await repo.list(tenant_id=tenant_id, page=page, page_size=page_size, filters=filters)
        return CreditNoteListResponse(items=[CreditNoteResponse.model_validate(c) for c in items], total=total, page=page, page_size=page_size)

    async def generate_receipt(self, payment_id: UUID, tenant_id: str):
        from app.models.billing import Receipt
        from app.schemas.billing import ReceiptResponse
        pay_repo = BaseRepository(Payment, self.db)
        payment = await pay_repo.get_by_id(payment_id, tenant_id)
        if not payment:
            raise NotFoundError("Payment not found")
        if payment.status != PaymentStatus.SUCCESS:
            raise BadRequestError("Receipt only for successful payments")
        receipt_repo = BaseRepository(Receipt, self.db)
        existing = (await self.db.execute(select(Receipt).where(Receipt.payment_id == payment_id, Receipt.is_deleted == False))).scalar_one_or_none()
        if existing:
            return ReceiptResponse.model_validate(existing)
        count = (await self.db.execute(select(func.count()).select_from(Receipt).where(Receipt.tenant_id == tenant_id))).scalar_one()
        receipt = await receipt_repo.create(
            tenant_id=tenant_id, receipt_number=f"RCP-{str(count + 1).zfill(5)}",
            payment_id=payment_id, invoice_id=payment.invoice_id,
            client_id=payment.client_id, amount=payment.amount,
            currency=payment.currency, issued_at=datetime.now(timezone.utc),
        )
        return ReceiptResponse.model_validate(receipt)

    async def consolidate_invoices(self, tenant_id: str, client_id: UUID, invoice_ids: list[UUID], created_by: UUID):
        stmt = select(Invoice).where(Invoice.id.in_(invoice_ids), Invoice.tenant_id == tenant_id, Invoice.client_id == client_id, Invoice.is_deleted == False)
        invoices = (await self.db.execute(stmt)).scalars().all()
        if len(invoices) < 2:
            raise BadRequestError("Need at least 2 invoices to consolidate")
        subtotal = sum(i.subtotal for i in invoices)
        tax_total = sum(i.tax_amount for i in invoices)
        invoice_number = await self._next_invoice_number(tenant_id)
        consolidated = await self.invoice_repo.create(
            tenant_id=tenant_id, invoice_number=invoice_number, client_id=client_id,
            status=InvoiceStatus.DRAFT, subtotal=subtotal, tax_amount=tax_total,
            discount_amount=Decimal("0"), total_amount=subtotal + tax_total,
            paid_amount=Decimal("0"), currency="INR", issue_date=datetime.now(timezone.utc),
            notes=f"Consolidated: {', '.join(str(i.invoice_number) for i in invoices)}",
        )
        for inv in invoices:
            await self.invoice_repo.soft_delete(inv.id, tenant_id)
        return InvoiceResponse.model_validate(consolidated)

    async def _next_invoice_number(self, tenant_id: str) -> str:
        count = (await self.db.execute(select(func.count()).select_from(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.is_deleted == False))).scalar_one()
        return f"INV-{str(count + 1).zfill(5)}"

    async def get_client_ledger(self, tenant_id: str, client_id: UUID,
                                from_date: str | None = None, to_date: str | None = None) -> dict:
        """Full ledger for a client — invoices (debit) + payments (credit) with running balance."""
        from app.models.billing import PaymentStatus
        from datetime import datetime, timezone

        inv_stmt = select(Invoice).where(
            Invoice.client_id == client_id,
            Invoice.tenant_id == tenant_id,
            Invoice.is_deleted == False,
        )
        if from_date:
            inv_stmt = inv_stmt.where(Invoice.issue_date >= datetime.fromisoformat(from_date))
        if to_date:
            inv_stmt = inv_stmt.where(Invoice.issue_date <= datetime.fromisoformat(to_date))
        inv_stmt = inv_stmt.order_by(Invoice.issue_date.asc())
        invoices = (await self.db.execute(inv_stmt)).scalars().all()

        pay_stmt = select(Payment).where(
            Payment.client_id == client_id,
            Payment.tenant_id == tenant_id,
            Payment.status == PaymentStatus.SUCCESS,
            Payment.is_deleted == False,
        )
        if from_date:
            pay_stmt = pay_stmt.where(Payment.paid_at >= datetime.fromisoformat(from_date))
        if to_date:
            pay_stmt = pay_stmt.where(Payment.paid_at <= datetime.fromisoformat(to_date))
        pay_stmt = pay_stmt.order_by(Payment.paid_at.asc())
        payments = (await self.db.execute(pay_stmt)).scalars().all()

        ledger = []
        for inv in invoices:
            ledger.append({
                "date": inv.issue_date.isoformat() if inv.issue_date else "",
                "description": f"Invoice {inv.invoice_number}",
                "debit": float(inv.total_amount),
                "credit": None,
                "type": "invoice",
                "ref_id": str(inv.id),
                "ref_number": inv.invoice_number,
            })
        for pay in payments:
            ledger.append({
                "date": (pay.paid_at or pay.created_at).isoformat(),
                "description": f"Payment — {pay.payment_method or 'Online'}",
                "debit": None,
                "credit": float(pay.amount),
                "type": "payment",
                "ref_id": str(pay.id),
                "ref_number": None,
            })

        ledger.sort(key=lambda x: x["date"])
        balance = 0.0
        for entry in ledger:
            if entry["debit"]:
                balance += entry["debit"]
            if entry["credit"]:
                balance -= entry["credit"]
            entry["balance"] = round(balance, 2)

        ledger.reverse()
        total_invoiced = sum(float(i.total_amount) for i in invoices)
        total_paid = sum(float(p.amount) for p in payments)
        return success_response({
            "client_id": str(client_id),
            "total_invoiced": round(total_invoiced, 2),
            "total_paid": round(total_paid, 2),
            "balance_due": round(total_invoiced - total_paid, 2),
            "transactions": ledger,
        })
