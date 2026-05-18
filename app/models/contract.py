from sqlalchemy import Column, String, Text, ForeignKey, DateTime, Boolean, Numeric, Enum as SAEnum, Integer, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel, TenantMixin


class BillingFrequency(str, enum.Enum):
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    HALF_YEARLY = "half_yearly"
    YEARLY = "yearly"
    ONE_TIME = "one_time"


class ContractType(str, enum.Enum):
    FIXED_FEE = "fixed_fee"
    HOURLY = "hourly"
    RETAINER = "retainer"
    PROJECT_BASED = "project_based"
    MILESTONE = "milestone"


class ContractStatus(str, enum.Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    EXPIRED = "expired"
    TERMINATED = "terminated"
    RENEWED = "renewed"


class Contract(TenantMixin, BaseModel):
    """
    Retainer & Contract Management.
    Supports fixed-fee, hourly, and retainer models with auto-renewal.
    """
    __tablename__ = "contracts"

    title = Column(String(500), nullable=False)
    contract_number = Column(String(50), nullable=True, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    assigned_to = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)

    contract_type = Column(SAEnum(ContractType), nullable=False)
    status = Column(SAEnum(ContractStatus), default=ContractStatus.DRAFT, nullable=False, index=True)

    # Financials
    value = Column(Numeric(14, 2), nullable=True)           # total contract value
    hourly_rate = Column(Numeric(10, 2), nullable=True)     # for hourly contracts
    retainer_amount = Column(Numeric(12, 2), nullable=True) # monthly retainer

    # Dates
    start_date = Column(DateTime(timezone=True), nullable=True)
    end_date = Column(DateTime(timezone=True), nullable=True, index=True)
    auto_renew = Column(Boolean, default=False)
    renewal_period_months = Column(Integer, default=12)
    next_renewal_date = Column(DateTime(timezone=True), nullable=True)

    # Content
    scope_of_work = Column(Text, nullable=True)
    terms_and_conditions = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    billing_frequency = Column(SAEnum(BillingFrequency), nullable=True)
    services_included = Column(JSON, nullable=True)  # list of service name strings

    # Relationships
    client = relationship("Client", lazy="noload")
    assigned_user = relationship("User", lazy="noload")
