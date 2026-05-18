from sqlalchemy import Column, String, Boolean, ForeignKey, Text, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel, TenantMixin


class ClientType(str, enum.Enum):
    INDIVIDUAL = "individual"
    COMPANY = "company"
    PARTNERSHIP = "partnership"
    LLP = "llp"
    TRUST = "trust"


class ClientStatus(str, enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    PROSPECT = "prospect"
    ARCHIVED = "archived"


class Client(TenantMixin, BaseModel):
    __tablename__ = "clients"

    display_name = Column(String(255), nullable=False, index=True)
    client_code = Column(String(50), nullable=True, index=True)
    client_type = Column(SAEnum(ClientType), default=ClientType.INDIVIDUAL)
    status = Column(SAEnum(ClientStatus), default=ClientStatus.ACTIVE)

    # Contact
    email = Column(String(255), nullable=True)
    phone = Column(String(20), nullable=True)
    alternate_phone = Column(String(20), nullable=True)
    address = Column(Text, nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    pincode = Column(String(10), nullable=True)
    country = Column(String(100), default="India")

    # Business identifiers
    pan = Column(String(20), nullable=True, index=True)
    gstin = Column(String(20), nullable=True, index=True)
    aadhaar = Column(String(20), nullable=True)
    cin = Column(String(25), nullable=True)  # Company Identification Number

    # Portal access
    portal_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    portal_enabled = Column(Boolean, default=False)

    # Assigned employee
    assigned_to = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    notes = Column(Text, nullable=True)
    tags = Column(String(500), nullable=True)  # comma-separated

    # ── Practive-parity: CA file number + filing group ────────────────────────
    file_number = Column(String(50), nullable=True, index=True)   # e.g. "CA-0042"
    client_group = Column(String(100), nullable=True, index=True) # e.g. "GST Group", "ITR Group"

    # Relationships
    tenant = relationship("Tenant", back_populates="clients")
    tasks = relationship("Task", back_populates="client", lazy="noload")
    invoices = relationship("Invoice", back_populates="client", lazy="noload")
    documents = relationship("Document", back_populates="client", lazy="noload")
    credentials = relationship("CredentialVault", back_populates="client", lazy="noload")
    contacts = relationship("Contact", back_populates="client", lazy="noload")
    relationship_history = relationship("ClientRelationshipHistory", back_populates="client", lazy="noload")


class Contact(TenantMixin, BaseModel):
    """Contact hierarchy — multiple contacts per client (SOW: Client Management)."""
    __tablename__ = "contacts"

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    designation = Column(String(100), nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(20), nullable=True)
    is_primary = Column(Boolean, default=False)
    department = Column(String(100), nullable=True)
    notes = Column(String(500), nullable=True)

    client = relationship("Client", back_populates="contacts")


class ClientRelationshipHistory(TenantMixin, BaseModel):
    """Client relationship history — SOW: Client Management."""
    __tablename__ = "client_relationship_history"

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    event_type = Column(String(100), nullable=False)   # e.g. "meeting", "call", "email", "proposal"
    summary = Column(Text, nullable=False)
    recorded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    event_date = Column(String(30), nullable=False)    # ISO date string

    client = relationship("Client", back_populates="relationship_history")
    recorded_by_user = relationship("User", lazy="noload")


class ServicePackage(TenantMixin, BaseModel):
    """Service packages that can be assigned to clients with custom pricing."""
    __tablename__ = "service_packages"

    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    base_price = Column(String(20), nullable=True)  # stored as string for flexibility
    services = Column(Text, nullable=True)  # JSON list of service names
    is_active = Column(Boolean, default=True)

    client_assignments = relationship("ClientServicePackage", back_populates="package", lazy="noload")


class ClientServicePackage(TenantMixin, BaseModel):
    """Join table: client ↔ service package with optional custom pricing."""
    __tablename__ = "client_service_packages"

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    package_id = Column(UUID(as_uuid=True), ForeignKey("service_packages.id", ondelete="CASCADE"), nullable=False)
    custom_price = Column(String(20), nullable=True)
    notes = Column(String(500), nullable=True)
    assigned_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    client = relationship("Client", lazy="noload")
    package = relationship("ServicePackage", back_populates="client_assignments", lazy="noload")
