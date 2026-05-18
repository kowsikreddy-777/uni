from sqlalchemy import Column, String, Numeric, Integer, ForeignKey, DateTime, Text, Enum as SAEnum, Boolean, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel, TenantMixin


class InvoiceStatus(str, enum.Enum):
    DRAFT = "draft"
    SENT = "sent"
    PARTIALLY_PAID = "partially_paid"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"
    VOID = "void"


class PaymentStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCESS = "success"
    FAILED = "failed"
    REFUNDED = "refunded"


class Invoice(TenantMixin, BaseModel):
    __tablename__ = "invoices"

    invoice_number = Column(String(50), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    status = Column(SAEnum(InvoiceStatus), default=InvoiceStatus.DRAFT, nullable=False, index=True)

    subtotal = Column(Numeric(12, 2), default=0, nullable=False)
    tax_amount = Column(Numeric(12, 2), default=0, nullable=False)
    discount_amount = Column(Numeric(12, 2), default=0, nullable=False)
    total_amount = Column(Numeric(12, 2), default=0, nullable=False)
    paid_amount = Column(Numeric(12, 2), default=0, nullable=False)
    currency = Column(String(10), default="INR", nullable=False)

    issue_date = Column(DateTime(timezone=True), nullable=False)
    due_date = Column(DateTime(timezone=True), nullable=True)
    paid_date = Column(DateTime(timezone=True), nullable=True)

    notes = Column(Text, nullable=True)
    terms = Column(Text, nullable=True)
    is_recurring = Column(Boolean, default=False)
    recurrence_rule = Column(String(200), nullable=True)

    # Relationships
    client = relationship("Client", back_populates="invoices")
    line_items = relationship("InvoiceLineItem", back_populates="invoice", lazy="selectin")
    payments = relationship("Payment", back_populates="invoice", lazy="noload")


class InvoiceLineItem(BaseModel):
    __tablename__ = "invoice_line_items"

    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    description = Column(String(500), nullable=False)
    quantity = Column(Numeric(10, 2), default=1, nullable=False)
    unit_price = Column(Numeric(12, 2), nullable=False)
    tax_rate = Column(Numeric(5, 2), default=0)
    amount = Column(Numeric(12, 2), nullable=False)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True)

    invoice = relationship("Invoice", back_populates="line_items")


class Payment(TenantMixin, BaseModel):
    __tablename__ = "payments"

    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(10), default="INR")
    status = Column(SAEnum(PaymentStatus), default=PaymentStatus.PENDING, nullable=False, index=True)

    gateway = Column(String(50), default="razorpay")
    gateway_order_id = Column(String(200), nullable=True, index=True)
    gateway_payment_id = Column(String(200), nullable=True, index=True)
    gateway_signature = Column(String(500), nullable=True)
    gateway_response = Column(Text, nullable=True)  # raw JSON

    payment_method = Column(String(50), nullable=True)  # upi, card, netbanking
    paid_at = Column(DateTime(timezone=True), nullable=True)

    invoice = relationship("Invoice", back_populates="payments")


class ExpenseCategory(str, enum.Enum):
    TRAVEL = "travel"
    OFFICE = "office"
    SOFTWARE = "software"
    MARKETING = "marketing"
    UTILITIES = "utilities"
    OTHER = "other"


class Expense(TenantMixin, BaseModel):
    __tablename__ = "expenses"

    title = Column(String(255), nullable=False)
    category = Column(SAEnum(ExpenseCategory), default=ExpenseCategory.OTHER, nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(10), default="INR")
    expense_date = Column(DateTime(timezone=True), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id"), nullable=True, index=True)
    incurred_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    is_billable = Column(Boolean, default=False)
    receipt_url = Column(String(1000), nullable=True)
    notes = Column(String(1000), nullable=True)
    is_reimbursed = Column(Boolean, default=False)

    client = relationship("Client", lazy="noload")
    incurred_by_user = relationship("User", lazy="noload")


class CreditNote(TenantMixin, BaseModel):
    __tablename__ = "credit_notes"

    credit_note_number = Column(String(50), nullable=False, index=True)
    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    reason = Column(String(500), nullable=False)
    issue_date = Column(DateTime(timezone=True), nullable=False)
    is_applied = Column(Boolean, default=False)
    applied_to_invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=True)

    invoice = relationship("Invoice", foreign_keys=[invoice_id], lazy="noload")
    client = relationship("Client", lazy="noload")


class Receipt(TenantMixin, BaseModel):
    """Payment receipt — generated after successful payment (SOW: receipt generation)."""
    __tablename__ = "receipts"

    receipt_number = Column(String(50), nullable=False, index=True)
    payment_id = Column(UUID(as_uuid=True), ForeignKey("payments.id"), nullable=False, index=True)
    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(10), default="INR")
    issued_at = Column(DateTime(timezone=True), nullable=False)
    pdf_url = Column(String(1000), nullable=True)   # S3/local path to generated PDF
    notes = Column(String(500), nullable=True)

    payment = relationship("Payment", lazy="noload")
    invoice = relationship("Invoice", foreign_keys=[invoice_id], lazy="noload")
    client = relationship("Client", lazy="noload")


# ── Consulting Industry Models ────────────────────────────────────────────────

class MilestoneStatus(str, enum.Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    INVOICED = "invoiced"


class Milestone(TenantMixin, BaseModel):
    """Milestone billing — SOW Consulting vertical."""
    __tablename__ = "milestones"

    contract_id = Column(UUID(as_uuid=True), ForeignKey("contracts.id"), nullable=True, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(10), default="INR")
    due_date = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(SAEnum(MilestoneStatus), default=MilestoneStatus.PENDING, nullable=False, index=True)
    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    client = relationship("Client", lazy="noload")
    invoice = relationship("Invoice", foreign_keys=[invoice_id], lazy="noload")


# ── Multiple Billing Entities (Module 6) ──────────────────────────────────────

class BillingEntity(TenantMixin, BaseModel):
    """Multiple billing entities per firm (different GST numbers/addresses)."""
    __tablename__ = "billing_entities"

    name = Column(String(255), nullable=False)
    gstin = Column(String(20), nullable=True)
    address = Column(Text, nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    pincode = Column(String(10), nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(20), nullable=True)
    is_default = Column(Boolean, default=False, nullable=False)
    bank_name = Column(String(255), nullable=True)
    bank_account = Column(String(50), nullable=True)
    bank_ifsc = Column(String(20), nullable=True)


# ── Proforma / Quotation (Module 6) ──────────────────────────────────────────

class ProformaStatus(str, enum.Enum):
    DRAFT = "draft"
    SENT = "sent"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CONVERTED = "converted"


class Proforma(TenantMixin, BaseModel):
    """Proforma invoice / quotation with accept/reject workflow."""
    __tablename__ = "proformas"

    proforma_number = Column(String(50), nullable=False, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    status = Column(SAEnum(ProformaStatus), default=ProformaStatus.DRAFT, nullable=False, index=True)
    line_items = Column(JSON, nullable=True)   # [{description, qty, unit_price, tax_rate, amount}]
    subtotal = Column(Numeric(12, 2), default=0)
    tax_amount = Column(Numeric(12, 2), default=0)
    total_amount = Column(Numeric(12, 2), default=0)
    currency = Column(String(10), default="INR")
    issue_date = Column(DateTime(timezone=True), nullable=True)
    valid_until = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=True)
    converted_invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    client = relationship("Client", lazy="noload")


# ── Payment Reminder Config (Module 7) ────────────────────────────────────────

class PaymentReminderConfig(TenantMixin, BaseModel):
    """Configurable payment reminder schedule per tenant."""
    __tablename__ = "payment_reminder_configs"

    name = Column(String(255), nullable=False, default="Default Reminder")
    interval_days = Column(Integer, nullable=False, default=7)
    channel = Column(String(20), nullable=False, default="email")  # email, sms, whatsapp
    message_template = Column(Text, nullable=True)   # legacy single-field template
    template_subject = Column(String(500), nullable=True)
    template_body = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    send_payment_link = Column(Boolean, default=True, nullable=False)
