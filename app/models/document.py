from sqlalchemy import Column, String, Integer, ForeignKey, Boolean, Enum as SAEnum, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel, TenantMixin


class Document(TenantMixin, BaseModel):
    __tablename__ = "documents"

    name = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(1000), nullable=False)   # S3 key or local path
    file_size = Column(Integer, nullable=True)          # bytes
    mime_type = Column(String(100), nullable=True)
    version = Column(Integer, default=1, nullable=False)

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id"), nullable=True, index=True)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    folder = Column(String(255), nullable=True)
    is_client_visible = Column(Boolean, default=False)
    tags = Column(String(500), nullable=True)

    # Relationships
    client = relationship("Client", back_populates="documents")


class CredentialVault(TenantMixin, BaseModel):
    """Encrypted credential storage per client."""
    __tablename__ = "credential_vault"

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    label = Column(String(255), nullable=False)       # e.g. "GST Portal Login"
    portal_url = Column(String(500), nullable=True)
    username = Column(String(255), nullable=True)
    encrypted_password = Column(String(1000), nullable=True)  # AES-256 encrypted
    notes = Column(String(1000), nullable=True)
    expiry_date = Column(String(50), nullable=True)

    client = relationship("Client", back_populates="credentials")


class DocumentInOutRegister(TenantMixin, BaseModel):
    """Tracks document in/out movement — who received/sent what document."""
    __tablename__ = "document_inout_register"

    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id"), nullable=True, index=True)
    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    action = Column(String(20), nullable=False)  # "in" | "out"
    party_name = Column(String(255), nullable=True)   # external party name
    purpose = Column(String(500), nullable=True)
    handled_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    action_date = Column(DateTime(timezone=True), nullable=False)
    remarks = Column(String(500), nullable=True)

    document = relationship("Document", lazy="noload")
    client = relationship("Client", lazy="noload")


class DSCRecord(TenantMixin, BaseModel):
    """
    Digital Signature Certificate (DSC) management — SOW CA vertical.
    Tracks DSC tokens, expiry, and usage per client/director.
    """
    __tablename__ = "dsc_records"

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)  # optional
    holder_name = Column(String(255), nullable=False)
    din_or_pan = Column(String(50), nullable=True)
    dsc_class = Column(String(20), nullable=True)   # Class 2, Class 3
    issued_by = Column(String(255), nullable=True)  # Certifying Authority
    issue_date = Column(DateTime(timezone=True), nullable=True)
    expiry_date = Column(DateTime(timezone=True), nullable=True, index=True)
    token_serial = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True)
    notes = Column(String(500), nullable=True)
    custodian_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)  # who holds the token

    client = relationship("Client", lazy="noload")


class DocumentVersion(TenantMixin, BaseModel):
    """Version history for documents — file version control (Module 9)."""
    __tablename__ = "document_versions"

    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    file_path = Column(String(1000), nullable=False)
    file_size = Column(Integer, nullable=True)
    original_filename = Column(String(255), nullable=True)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    change_notes = Column(String(500), nullable=True)

    document = relationship("Document", lazy="noload")
    uploader = relationship("User", lazy="noload")


class CredentialShare(TenantMixin, BaseModel):
    """Tracks which team members have access to a credential."""
    __tablename__ = "credential_shares"

    credential_id = Column(UUID(as_uuid=True), ForeignKey("credential_vault.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    shared_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    can_reveal = Column(Boolean, default=False)
    expires_at = Column(String(50), nullable=True)
