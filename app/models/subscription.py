"""
Subscription & Billing models.
  Plan               — available SaaS plans
  TenantSubscription — one active subscription per tenant
  SubscriptionPayment — payment records for subscriptions
"""
import enum
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Column, String, Boolean, Numeric, Integer, DateTime, Text, ForeignKey, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.db.base import BaseModel, TenantMixin


class BillingCycle(str, enum.Enum):
    MONTHLY = "monthly"
    YEARLY  = "yearly"


class SubscriptionStatus(str, enum.Enum):
    TRIAL     = "trial"
    ACTIVE    = "active"
    EXPIRED   = "expired"
    CANCELLED = "cancelled"


class SubPaymentStatus(str, enum.Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED  = "failed"


class Plan(BaseModel):
    __tablename__ = "plans"

    name            = Column(String(100), nullable=False, unique=True)
    slug            = Column(String(50),  nullable=False, unique=True)
    price_monthly   = Column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    price_yearly    = Column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    max_clients     = Column(Integer, nullable=False, default=10)
    max_users       = Column(Integer, nullable=False, default=5)
    trial_days      = Column(Integer, nullable=False, default=14)
    features        = Column(JSONB, nullable=False, default=list)
    is_active       = Column(Boolean, default=True, nullable=False)
    is_recommended  = Column(Boolean, default=False, nullable=False)
    sort_order      = Column(Integer, default=0, nullable=False)

    subscriptions = relationship("TenantSubscription", back_populates="plan")


class TenantSubscription(BaseModel, TenantMixin):
    __tablename__ = "tenant_subscriptions"

    plan_id                = Column(UUID(as_uuid=True), ForeignKey("plans.id"), nullable=False)
    status                 = Column(SAEnum(SubscriptionStatus, values_callable=lambda x: [e.value for e in x]), nullable=False, default=SubscriptionStatus.TRIAL)
    billing_cycle          = Column(SAEnum(BillingCycle, values_callable=lambda x: [e.value for e in x]), nullable=False, default=BillingCycle.MONTHLY)
    start_date             = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    end_date               = Column(DateTime(timezone=True), nullable=True)
    trial_end              = Column(DateTime(timezone=True), nullable=True)
    gateway_subscription_id = Column(String(200), nullable=True)
    cancelled_at           = Column(DateTime(timezone=True), nullable=True)
    cancel_reason          = Column(Text, nullable=True)

    plan     = relationship("Plan", back_populates="subscriptions")
    payments = relationship("SubscriptionPayment", back_populates="subscription")


class SubscriptionPayment(BaseModel, TenantMixin):
    __tablename__ = "subscription_payments"

    subscription_id    = Column(UUID(as_uuid=True), ForeignKey("tenant_subscriptions.id"), nullable=False)
    amount             = Column(Numeric(10, 2), nullable=False)
    currency           = Column(String(10), nullable=False, default="INR")
    status             = Column(SAEnum(SubPaymentStatus, values_callable=lambda x: [e.value for e in x]), nullable=False, default=SubPaymentStatus.PENDING)
    payment_gateway    = Column(String(50), nullable=False, default="razorpay")
    transaction_id     = Column(String(200), nullable=True)
    gateway_order_id   = Column(String(200), nullable=True)
    gateway_payment_id = Column(String(200), nullable=True)
    gateway_signature  = Column(String(500), nullable=True)
    billing_cycle      = Column(SAEnum(BillingCycle, values_callable=lambda x: [e.value for e in x]), nullable=False, default=BillingCycle.MONTHLY)
    paid_at            = Column(DateTime(timezone=True), nullable=True)
    notes              = Column(Text, nullable=True)

    subscription = relationship("TenantSubscription", back_populates="payments")
