from uuid import UUID
from datetime import datetime
from decimal import Decimal
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, field_validator
from app.schemas.common import PaginatedResponse


class LineItemCreate(BaseModel):
    description: str
    quantity: Decimal = Decimal("1")
    unit_price: Decimal
    tax_rate: Decimal = Decimal("0")
    task_id: Optional[UUID] = None

    @field_validator("quantity")
    @classmethod
    def quantity_positive(cls, v: Decimal) -> Decimal:
        if v <= 0:
            raise ValueError("quantity must be greater than 0")
        return v

    @field_validator("unit_price")
    @classmethod
    def unit_price_non_negative(cls, v: Decimal) -> Decimal:
        if v < 0:
            raise ValueError("unit_price must be >= 0")
        return v

    @field_validator("tax_rate")
    @classmethod
    def tax_rate_range(cls, v: Decimal) -> Decimal:
        if not (Decimal("0") <= v <= Decimal("100")):
            raise ValueError("tax_rate must be between 0 and 100")
        return v


class InvoiceCreate(BaseModel):
    client_id: UUID
    issue_date: datetime
    due_date: Optional[datetime] = None
    line_items: List[LineItemCreate]
    notes: Optional[str] = None
    terms: Optional[str] = None
    is_recurring: bool = False
    recurrence_rule: Optional[str] = None

    @field_validator("line_items")
    @classmethod
    def at_least_one_line_item(cls, v: list) -> list:
        if not v:
            raise ValueError("Invoice must have at least one line item")
        return v


class InvoiceUpdate(BaseModel):
    status: Optional[str] = None
    due_date: Optional[datetime] = None
    notes: Optional[str] = None
    terms: Optional[str] = None


class LineItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    description: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    amount: Decimal


class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    invoice_number: str
    client_id: UUID
    status: str
    subtotal: Decimal
    tax_amount: Decimal
    discount_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    currency: str
    issue_date: datetime
    due_date: Optional[datetime] = None
    paid_date: Optional[datetime] = None
    notes: Optional[str] = None
    terms: Optional[str] = None
    is_recurring: bool = False
    created_at: datetime


class InvoiceListResponse(PaginatedResponse):
    items: List[InvoiceResponse]


# ── Expense schemas ───────────────────────────────────────────────────────────
class ExpenseCreate(BaseModel):
    title: str
    category: str = "other"
    amount: Decimal
    expense_date: datetime
    client_id: Optional[UUID] = None
    task_id: Optional[UUID] = None
    is_billable: bool = False
    receipt_url: Optional[str] = None
    notes: Optional[str] = None


class ExpenseUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    amount: Optional[Decimal] = None
    is_billable: Optional[bool] = None
    is_reimbursed: Optional[bool] = None
    notes: Optional[str] = None


class ExpenseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    category: str
    amount: Decimal
    currency: str
    expense_date: datetime
    client_id: Optional[UUID]
    task_id: Optional[UUID]
    incurred_by: UUID
    is_billable: bool
    is_reimbursed: bool
    receipt_url: Optional[str]
    notes: Optional[str]
    created_at: datetime


class ExpenseListResponse(PaginatedResponse):
    items: List[ExpenseResponse]


# ── Credit Note schemas ───────────────────────────────────────────────────────
class CreditNoteCreate(BaseModel):
    invoice_id: UUID
    client_id: UUID
    amount: Decimal
    reason: str
    issue_date: datetime


class CreditNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    credit_note_number: str
    invoice_id: UUID
    client_id: UUID
    amount: Decimal
    reason: str
    issue_date: datetime
    is_applied: bool
    created_at: datetime


class CreditNoteListResponse(PaginatedResponse):
    items: List[CreditNoteResponse]


# ── Receipt schemas ───────────────────────────────────────────────────────────
class ReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    receipt_number: str
    payment_id: UUID
    invoice_id: UUID
    client_id: UUID
    amount: Decimal
    currency: str
    issued_at: datetime
    pdf_url: Optional[str]
    created_at: datetime


# ── Consolidated billing ──────────────────────────────────────────────────────
class ConsolidateInvoicesRequest(BaseModel):
    client_id: UUID
    invoice_ids: List[UUID]
