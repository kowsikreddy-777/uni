from sqlalchemy import Column, String, Text, ForeignKey, UniqueConstraint, Boolean
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.db.base import BaseModel, TenantMixin

# All modules that can have per-role permissions toggled
PERMISSION_MODULES = [
    "clients", "tasks", "billing", "contracts", "credentials",
    "compliance", "documents", "timesheets", "attendance",
    "communications", "reports", "settings", "users", "portal",
    "integrations",
]

# Default permission sets per system role
DEFAULT_PERMISSIONS: dict[str, dict] = {
    "super_admin": {m: {"read": True, "write": True, "delete": True} for m in PERMISSION_MODULES},
    "admin":       {m: {"read": True, "write": True, "delete": True} for m in PERMISSION_MODULES},
    "manager": {
        **{m: {"read": True, "write": True, "delete": False} for m in PERMISSION_MODULES},
        "settings": {"read": True, "write": False, "delete": False},
        "users":    {"read": True, "write": False, "delete": False},
    },
    "employee": {
        "clients":       {"read": True,  "write": False, "delete": False},
        "tasks":         {"read": True,  "write": True,  "delete": False},
        "billing":       {"read": False, "write": False, "delete": False},
        "contracts":     {"read": True,  "write": False, "delete": False},
        "credentials":   {"read": False, "write": False, "delete": False},
        "compliance":    {"read": True,  "write": False, "delete": False},
        "documents":     {"read": True,  "write": True,  "delete": False},
        "timesheets":    {"read": True,  "write": True,  "delete": False},
        "attendance":    {"read": True,  "write": True,  "delete": False},
        "communications":{"read": True,  "write": True,  "delete": False},
        "reports":       {"read": False, "write": False, "delete": False},
        "settings":      {"read": False, "write": False, "delete": False},
        "users":         {"read": False, "write": False, "delete": False},
        "portal":        {"read": False, "write": False, "delete": False},
        "integrations":  {"read": False, "write": False, "delete": False},
    },
    "client": {
        "clients":       {"read": True,  "write": False, "delete": False},
        "tasks":         {"read": True,  "write": False, "delete": False},
        "billing":       {"read": True,  "write": False, "delete": False},
        "contracts":     {"read": True,  "write": False, "delete": False},
        "credentials":   {"read": False, "write": False, "delete": False},
        "compliance":    {"read": True,  "write": False, "delete": False},
        "documents":     {"read": True,  "write": True,  "delete": False},
        "timesheets":    {"read": False, "write": False, "delete": False},
        "attendance":    {"read": False, "write": False, "delete": False},
        "communications":{"read": True,  "write": True,  "delete": False},
        "reports":       {"read": False, "write": False, "delete": False},
        "settings":      {"read": False, "write": False, "delete": False},
        "users":         {"read": False, "write": False, "delete": False},
        "portal":        {"read": True,  "write": True,  "delete": False},
        "integrations":  {"read": False, "write": False, "delete": False},
    },
}


class Role(TenantMixin, BaseModel):
    """
    Tenant-scoped roles. Four system roles are seeded per tenant:
    SUPER_ADMIN, ADMIN, MANAGER, EMPLOYEE, CLIENT.
    Custom roles can be added per tenant with granular per-module permissions.
    """
    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_role_tenant_name"),
    )

    name = Column(String(50), nullable=False, index=True)
    description = Column(Text, nullable=True)
    is_system = Column(Boolean, default=False, nullable=False)  # system roles cannot be deleted

    # Granular permissions: {"clients": {"read": true, "write": true, "delete": false}, ...}
    permissions = Column(JSONB, nullable=True)

    # Relationships
    user_roles = relationship("UserRole", back_populates="role", lazy="noload")

    def get_permissions(self) -> dict:
        """Return effective permissions, falling back to defaults for system roles."""
        if self.permissions:
            return self.permissions
        return DEFAULT_PERMISSIONS.get(self.name.lower(), {})


class UserRole(BaseModel):
    """
    Many-to-many: User <-> Role per tenant.
    A user can hold multiple roles (e.g. ADMIN + EMPLOYEE).
    """
    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_role"),
    )

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role_id = Column(UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True)

    user = relationship("User", back_populates="user_roles", lazy="noload")
    role = relationship("Role", back_populates="user_roles", lazy="noload")
