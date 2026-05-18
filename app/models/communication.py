from sqlalchemy import Column, String, Text, ForeignKey, DateTime, Boolean, Enum as SAEnum, Integer, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
import enum
from app.db.base import BaseModel, TenantMixin


class ChannelType(str, enum.Enum):
    EMAIL = "email"
    SMS = "sms"
    WHATSAPP = "whatsapp"
    PUSH = "push"
    IN_APP = "in_app"


class MessageStatus(str, enum.Enum):
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    READ = "read"


class CommunicationLog(TenantMixin, BaseModel):
    """
    Logs every outbound communication — email, SMS, WhatsApp.
    Supports bulk messaging and message history per client.
    """
    __tablename__ = "communication_logs"

    channel = Column(SAEnum(ChannelType), nullable=False, index=True)
    status = Column(SAEnum(MessageStatus), default=MessageStatus.QUEUED, nullable=False, index=True)

    # Recipients
    recipient_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    recipient_client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=True, index=True)
    recipient_address = Column(String(255), nullable=False)  # email / phone number

    # Content
    subject = Column(String(500), nullable=True)
    body = Column(Text, nullable=False)
    template_id = Column(String(100), nullable=True)

    # Context
    sent_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    related_invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=True)
    related_task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id"), nullable=True)

    # Provider response
    provider_message_id = Column(String(200), nullable=True)
    provider_response = Column(Text, nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    delivered_at = Column(DateTime(timezone=True), nullable=True)
    failed_reason = Column(String(500), nullable=True)
    retry_count = Column(Integer, default=0)
    delivery_status = Column(String(50), nullable=True)  # delivered, opened, clicked, bounced, unsubscribed

    # Relationships
    recipient_user = relationship("User", foreign_keys=[recipient_user_id], lazy="noload")
    recipient_client = relationship("Client", lazy="noload")


class Notification(TenantMixin, BaseModel):
    """
    In-app notifications for users.
    """
    __tablename__ = "notifications"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    notification_type = Column(String(100), nullable=True, index=True)  # task_due, payment_received, etc.
    is_read = Column(Boolean, default=False, nullable=False, index=True)
    read_at = Column(DateTime(timezone=True), nullable=True)

    # Context links
    related_resource_type = Column(String(100), nullable=True)
    related_resource_id = Column(String(100), nullable=True)

    # Relationships
    user = relationship("User", lazy="noload")


class ChatMessage(TenantMixin, BaseModel):
    """Real-time chat between client and admin/staff."""
    __tablename__ = "chat_messages"

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    sender_type = Column(String(20), nullable=False)   # "client" | "admin" | "staff"
    sender_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    read_at = Column(DateTime(timezone=True), nullable=True)

    client = relationship("Client", lazy="noload")
    sender = relationship("User", lazy="noload")

    VALID_SENDER_TYPES = {"client", "admin", "staff"}

    @staticmethod
    def resolve_sender_type(role: str) -> str:
        """Map a user role string to a valid sender_type value."""
        if role == "client":
            return "client"
        return "admin"


class ClientActivityLog(TenantMixin, BaseModel):
    """Tracks every portal action for audit trail."""
    __tablename__ = "client_activity_logs"

    client_id = Column(UUID(as_uuid=True), ForeignKey("clients.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    action = Column(String(200), nullable=False)   # e.g. "viewed_invoice", "downloaded_doc"
    resource_type = Column(String(100), nullable=True)
    resource_id = Column(String(100), nullable=True)
    ip_address = Column(String(50), nullable=True)
    extra_data = Column(Text, nullable=True)  # JSON string

    client = relationship("Client", lazy="noload")


class WhatsAppTemplate(TenantMixin, BaseModel):
    """WhatsApp Business API message templates (Module 8)."""
    __tablename__ = "whatsapp_templates"

    name = Column(String(255), nullable=False)
    category = Column(String(50), nullable=True)   # MARKETING, UTILITY, AUTHENTICATION
    language = Column(String(10), default="en", nullable=False)
    body = Column(Text, nullable=False)
    variables = Column(JSON, nullable=True)  # list of variable names e.g. ["client_name", "amount"]
    approval_status = Column(String(50), default="pending", nullable=False)  # pending, approved, rejected
    template_id = Column(String(200), nullable=True)  # Meta template ID after approval
    header_text = Column(String(255), nullable=True)
    footer_text = Column(String(255), nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)


class EmailTemplate(TenantMixin, BaseModel):
    """Jinja2 HTML email templates for outbound communications."""
    __tablename__ = "email_templates"

    name = Column(String(255), nullable=False)
    subject = Column(String(500), nullable=False)
    html_body = Column(Text, nullable=False)
    template_type = Column(String(100), default="custom", nullable=False)  # invoice, reminder, welcome, custom
    variables = Column(JSON, nullable=True)  # list of variable names
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)


class UnsubscribeList(BaseModel):
    """Global unsubscribe list — email/phone addresses that opted out."""
    __tablename__ = "unsubscribe_list"

    email = Column(String(255), nullable=True, index=True)
    phone = Column(String(50), nullable=True, index=True)
    source = Column(String(100), default="manual", nullable=False)  # manual, sendgrid_webhook, email_link
