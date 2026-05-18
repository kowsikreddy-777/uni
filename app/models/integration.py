from sqlalchemy import Column, String, Boolean, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import BaseModel, TenantMixin


class TenantIntegration(TenantMixin, BaseModel):
    """
    Stores per-tenant integration connection state.
    Tokens are encrypted at rest using Fernet (see app/utils/encryption.py).
    """
    __tablename__ = "tenant_integrations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_tenant_integration_name"),
    )

    name = Column(String(100), nullable=False, index=True)       # razorpay, zoho, slack …
    category = Column(String(50), nullable=False)                # payments, accounting …
    is_connected = Column(Boolean, default=False, nullable=False)
    access_token = Column(Text, nullable=True)                   # encrypted
    refresh_token = Column(Text, nullable=True)                  # encrypted
    api_key = Column(Text, nullable=True)                        # encrypted
    api_secret = Column(Text, nullable=True)                     # encrypted
    webhook_secret = Column(Text, nullable=True)                 # encrypted
    extra_config = Column(Text, nullable=True)                   # JSON blob (org_id, workspace, etc.)
    last_synced_at = Column(String(50), nullable=True)           # ISO timestamp string
    sync_error = Column(Text, nullable=True)
