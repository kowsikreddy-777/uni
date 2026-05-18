from sqlalchemy import Column, String, Boolean, Text, Enum as SAEnum, Integer, ForeignKey
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel


class IndustryType(str, enum.Enum):
    CA = "ca"
    LAW = "law"
    CS = "cs"
    CONSULTING = "consulting"
    HR = "hr"
    MARKETING = "marketing"
    IT = "it"


class TenantStatus(str, enum.Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    TRIAL = "trial"
    CANCELLED = "cancelled"


class Tenant(BaseModel):
    __tablename__ = "tenants"

    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    domain = Column(String(255), unique=True, nullable=True, index=True)
    industry = Column(SAEnum(IndustryType), nullable=False)
    status = Column(SAEnum(TenantStatus), default=TenantStatus.TRIAL, nullable=False)
    logo_url = Column(String(500), nullable=True)
    primary_color = Column(String(10), nullable=True)
    timezone = Column(String(50), default="Asia/Kolkata", nullable=False)
    currency = Column(String(10), default="INR", nullable=False)
    subscription_plan = Column(String(50), default="trial", nullable=False)
    max_users = Column(Integer, default=10, nullable=False)
    settings = Column(Text, nullable=True)  # JSON blob for industry-specific config

    # Organization contact fields
    address = Column(Text, nullable=True)
    contact_email = Column(String(255), nullable=True)
    contact_phone = Column(String(30), nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(30), nullable=True)
    gstin = Column(String(20), nullable=True)

    # ── Practive parity: free SMS credits on signup ───────────────────────────
    sms_credits = Column(Integer, default=1000, nullable=False)  # 1000 free on signup

    # ── White-label branding extras ───────────────────────────────────────────
    secondary_color = Column(String(10), nullable=True)
    favicon_url = Column(String(500), nullable=True)
    app_name = Column(String(255), nullable=True)
    support_email = Column(String(255), nullable=True)
    support_phone = Column(String(30), nullable=True)
    footer_text = Column(String(500), nullable=True)
    hide_powered_by = Column(Boolean, default=False, nullable=False)

    # ── Industry terminology overrides (JSON) ─────────────────────────────────
    terminology_overrides = Column(Text, nullable=True)   # JSON dict
    extra_config = Column(Text, nullable=True)            # JSON dict for misc overrides

    # Relationships
    users = relationship("User", back_populates="tenant", lazy="noload")
    clients = relationship("Client", back_populates="tenant", lazy="noload")


from sqlalchemy.dialects.postgresql import UUID


class TenantWebsite(BaseModel):
    """White-label website builder per tenant (Module 10)."""
    __tablename__ = "tenant_websites"

    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    tagline = Column(String(500), nullable=True)
    about_text = Column(Text, nullable=True)
    services_list = Column(Text, nullable=True)   # JSON array of service names
    contact_info = Column(Text, nullable=True)    # JSON: {email, phone, address}
    terms_conditions = Column(Text, nullable=True)
    privacy_policy = Column(Text, nullable=True)
    hero_image_url = Column(String(500), nullable=True)
    is_published = Column(Boolean, default=False)
    custom_domain = Column(String(255), nullable=True, unique=True)


class TenantSMTPConfig(BaseModel):
    """Custom SMTP configuration per tenant for white-label email sending."""
    __tablename__ = "tenant_smtp_configs"

    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    host = Column(String(255), nullable=False)
    port = Column(Integer, default=587, nullable=False)
    username = Column(String(255), nullable=False)
    password_encrypted = Column(Text, nullable=True)  # AES-encrypted
    use_tls = Column(Boolean, default=True)
    from_email = Column(String(255), nullable=True)
    from_name = Column(String(255), nullable=True)
    is_verified = Column(Boolean, default=False)