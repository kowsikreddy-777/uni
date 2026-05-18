"""
Super Admin models:
  - Coupon / CouponRedemption
  - WebhookLog
  - GlobalBroadcast
"""
import enum
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Column, String, Boolean, Numeric, Integer, DateTime, Text, ForeignKey, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.base import BaseModel, TenantMixin


# ── Coupons ───────────────────────────────────────────────────────────────────

class DiscountType(str, enum.Enum):
    PERCENT = "percent"
    FIXED   = "fixed"


class Coupon(BaseModel):
    """Platform-level discount coupons managed by super admin."""
    __tablename__ = "coupons"

    code            = Column(String(50), nullable=False, unique=True, index=True)
    description     = Column(String(255), nullable=True)
    discount_type   = Column(SAEnum(DiscountType), nullable=False, default=DiscountType.PERCENT)
    discount_value  = Column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    max_uses        = Column(Integer, nullable=True)          # None = unlimited
    uses_count      = Column(Integer, nullable=False, default=0)
    valid_from      = Column(DateTime(timezone=True), nullable=True)
    valid_until     = Column(DateTime(timezone=True), nullable=True)
    is_active       = Column(Boolean, default=True, nullable=False)
    applicable_plan = Column(String(100), nullable=True)      # None = all plans

    redemptions = relationship("CouponRedemption", back_populates="coupon")


class CouponRedemption(BaseModel, TenantMixin):
    """Tracks which tenant redeemed which coupon."""
    __tablename__ = "coupon_redemptions"

    coupon_id   = Column(UUID(as_uuid=True), ForeignKey("coupons.id"), nullable=False, index=True)
    redeemed_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    plan_slug   = Column(String(100), nullable=True)

    coupon = relationship("Coupon", back_populates="redemptions")


# ── Webhook Logs ──────────────────────────────────────────────────────────────

class WebhookLogStatus(str, enum.Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    PENDING = "pending"


class WebhookLog(BaseModel):
    """Persisted log of every inbound Razorpay webhook event."""
    __tablename__ = "webhook_logs"

    gateway         = Column(String(50), nullable=False, default="razorpay")
    event_type      = Column(String(100), nullable=False, index=True)
    gateway_order_id   = Column(String(200), nullable=True, index=True)
    gateway_payment_id = Column(String(200), nullable=True, index=True)
    status          = Column(SAEnum(WebhookLogStatus), nullable=False, default=WebhookLogStatus.PENDING)
    raw_payload     = Column(Text, nullable=True)
    error_message   = Column(Text, nullable=True)
    tenant_id       = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True, index=True)
    retry_count     = Column(Integer, nullable=False, default=0)
    processed_at    = Column(DateTime(timezone=True), nullable=True)


# ── Global Broadcast ──────────────────────────────────────────────────────────

class GlobalBroadcast(BaseModel):
    """Announcements pushed by super admin to all tenant admins."""
    __tablename__ = "global_broadcasts"

    message         = Column(Text, nullable=False)
    push_alert      = Column(Boolean, default=False, nullable=False)
    sent_by         = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    sent_at         = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    recipient_count = Column(Integer, nullable=False, default=0)


# ── Global Email/SMS Template ─────────────────────────────────────────────────

class GlobalTemplate(BaseModel):
    """Global notification templates managed by super admin."""
    __tablename__ = "global_templates"

    channel     = Column(String(20), nullable=False, default="email", index=True)  # email | sms
    subject     = Column(String(500), nullable=True)
    sender_name = Column(String(200), nullable=True)
    body        = Column(Text, nullable=True)


# ── Global Industry Config ────────────────────────────────────────────────────

class GlobalIndustryConfig(BaseModel):
    """Super admin global industry module defaults."""
    __tablename__ = "global_industry_configs"

    vertical             = Column(String(100), nullable=False, default="CA Firm")
    auto_provision       = Column(Boolean, default=True, nullable=False)
    compliance_templates = Column(Boolean, default=False, nullable=False)
