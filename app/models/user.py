from sqlalchemy import Column, String, Boolean, ForeignKey, Enum as SAEnum, DateTime, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel, TenantMixin


class UserRoleEnum(str, enum.Enum):
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    MANAGER = "manager"
    EMPLOYEE = "employee"
    CLIENT = "client"


class User(TenantMixin, BaseModel):
    __tablename__ = "users"

    email = Column(String(255), nullable=True, index=True)
    phone = Column(String(20), nullable=True, index=True)
    full_name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=True)
    role = Column(SAEnum(UserRoleEnum, values_callable=lambda x: [e.value for e in x]), default=UserRoleEnum.EMPLOYEE, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    otp_secret = Column(String(64), nullable=True)
    totp_secret = Column(String(64), nullable=True)   # TOTP/2FA secret
    totp_enabled = Column(Boolean, default=False, nullable=False)
    avatar_url = Column(String(500), nullable=True)
    department = Column(String(100), nullable=True)
    designation = Column(String(100), nullable=True)
    device_token = Column(String(500), nullable=True)  # FCM device token for push notifications

    # Relationships
    tenant = relationship("Tenant", back_populates="users")
    refresh_tokens = relationship("RefreshToken", back_populates="user", lazy="noload")
    audit_logs = relationship("AuditLog", back_populates="user", lazy="noload")
    user_roles = relationship("UserRole", back_populates="user", lazy="noload")


class UserSettings(BaseModel):
    """Per-user preferences — notifications, appearance, language, timezone."""
    __tablename__ = "user_settings"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    notifications_enabled = Column(Boolean, default=True, nullable=False)
    email_notifications   = Column(Boolean, default=True, nullable=False)
    push_notifications    = Column(Boolean, default=True, nullable=False)
    task_alerts           = Column(Boolean, default=True, nullable=False)
    invoice_alerts        = Column(Boolean, default=True, nullable=False)
    compliance_reminders  = Column(Boolean, default=True, nullable=False)
    leave_alerts          = Column(Boolean, default=True, nullable=False)
    dark_mode             = Column(Boolean, default=False, nullable=False)
    language              = Column(String(10), default="en", nullable=False)
    timezone              = Column(String(50), default="Asia/Kolkata", nullable=False)

    user = relationship("User", foreign_keys=[user_id], lazy="noload")


class SecurityLog(BaseModel):
    """Login / security activity log per user."""
    __tablename__ = "security_logs"

    user_id    = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    action     = Column(String(100), nullable=False)   # login, logout, password_change, avatar_upload …
    ip_address = Column(String(50), nullable=True)
    user_agent = Column(Text, nullable=True)
    status     = Column(String(20), default="success", nullable=False)  # success | failed
    detail     = Column(Text, nullable=True)

    user = relationship("User", foreign_keys=[user_id], lazy="noload")


class PerformanceReview(TenantMixin, BaseModel):
    """Employee performance tracking — SOW: Employee Management."""
    __tablename__ = "performance_reviews"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    reviewer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    review_period = Column(String(50), nullable=False)   # e.g. "Q1-2025"
    rating = Column(String(10), nullable=False)          # e.g. "4.5"
    goals = Column(String(2000), nullable=True)
    achievements = Column(String(2000), nullable=True)
    areas_of_improvement = Column(String(2000), nullable=True)
    comments = Column(String(2000), nullable=True)
    review_date = Column(DateTime(timezone=True), nullable=False)

    user = relationship("User", foreign_keys=[user_id], lazy="noload")
    reviewer = relationship("User", foreign_keys=[reviewer_id], lazy="noload")
