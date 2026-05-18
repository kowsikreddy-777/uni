from sqlalchemy import Column, String, Boolean, ForeignKey, DateTime, Numeric, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.base import BaseModel, TenantMixin


class RefreshToken(BaseModel):
    __tablename__ = "refresh_tokens"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    token_hash = Column(String(255), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    is_revoked = Column(Boolean, default=False, nullable=False)
    device_info = Column(String(500), nullable=True)
    ip_address = Column(String(50), nullable=True)

    user = relationship("User", back_populates="refresh_tokens")


class AuditLog(TenantMixin, BaseModel):
    __tablename__ = "audit_logs"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(100), nullable=False, index=True)
    resource_type = Column(String(100), nullable=False, index=True)
    resource_id = Column(String(100), nullable=True)
    old_values = Column(String, nullable=True)   # JSON
    new_values = Column(String, nullable=True)   # JSON
    ip_address = Column(String(50), nullable=True)
    user_agent = Column(String(500), nullable=True)

    user = relationship("User", back_populates="audit_logs")


class PasswordResetToken(BaseModel):
    """Dedicated password reset token table — avoids storing reset state on the users row."""
    __tablename__ = "password_reset_tokens"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(255), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    is_used = Column(Boolean, default=False, nullable=False)

    user = relationship("User", lazy="noload")


class ITRFiling(TenantMixin, BaseModel):
    """Bulk ITR filing tracker — SOW CA vertical."""
    __tablename__ = "itr_filings"

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    pan = Column(String(20), nullable=False, index=True)
    assessment_year = Column(String(10), nullable=False)   # e.g. "2025-26"
    itr_form = Column(String(20), nullable=True)           # ITR-1, ITR-2, ITR-3, ITR-4
    filing_status = Column(String(50), default="pending", nullable=False, index=True)
    filed_at = Column(DateTime(timezone=True), nullable=True)
    acknowledgement_number = Column(String(100), nullable=True)
    refund_amount = Column(Numeric(12, 2), nullable=True)
    tax_payable = Column(Numeric(12, 2), nullable=True)
    notes = Column(Text, nullable=True)
