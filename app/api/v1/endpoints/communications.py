"""
Communication Hub endpoints — Email, SMS, WhatsApp, bulk messaging, logs, notifications.
"""
from uuid import UUID
from typing import Annotated, Optional, List
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query, BackgroundTasks, Request

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.repositories.base import BaseRepository
from app.models.communication import CommunicationLog, Notification, ChannelType, MessageStatus
from app.services.notification import NotificationService
from app.core.exceptions import NotFoundError
from app.utils.response import success_response
from pydantic import BaseModel

router = APIRouter()
StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]
AdminOrAbove = Annotated[User, Depends(has_role(Role.ADMIN, Role.SUPER_ADMIN))]


# ── Request schemas ───────────────────────────────────────────────────────────
class SendMessageRequest(BaseModel):
    channel: ChannelType
    recipient_address: str
    subject: Optional[str] = None
    body: str
    recipient_client_id: Optional[UUID] = None
    related_invoice_id: Optional[UUID] = None
    related_task_id: Optional[UUID] = None
    template_id: Optional[str] = None


class BulkMessageRequest(BaseModel):
    channel: ChannelType
    client_ids: List[UUID]
    subject: Optional[str] = None
    body: str
    template_id: Optional[str] = None


# ── Stats ─────────────────────────────────────────────────────────────────────
@router.get("/stats")
async def get_comm_stats(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    stmt = select(CommunicationLog).where(
        CommunicationLog.tenant_id == tenant_id,
        CommunicationLog.is_deleted == False,
    )
    logs = (await db.execute(stmt)).scalars().all()

    by_channel = {}
    for ch in ChannelType:
        by_channel[ch.value] = sum(1 for l in logs if l.channel == ch)

    by_status = {}
    for st in MessageStatus:
        by_status[st.value] = sum(1 for l in logs if l.status == st)

    return success_response({
        "total": len(logs),
        "by_channel": by_channel,
        "by_status": by_status,
    }, "Communication stats")


# ── Send single message ───────────────────────────────────────────────────────
@router.post("/send")
async def send_message(
    payload: SendMessageRequest,
    background_tasks: BackgroundTasks,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    repo = BaseRepository(CommunicationLog, db)
    log = await repo.create(
        tenant_id=tenant_id,
        channel=payload.channel,
        status=MessageStatus.QUEUED,
        recipient_address=payload.recipient_address,
        subject=payload.subject,
        body=payload.body,
        sent_by=current_user.id,
        recipient_client_id=payload.recipient_client_id,
        related_invoice_id=payload.related_invoice_id,
        related_task_id=payload.related_task_id,
        template_id=payload.template_id,
    )
    log_id = log.id

    async def _send_and_update():
        from app.db.session import AsyncSessionLocal
        from app.models.client import Client
        from sqlalchemy import select as sa_select

        notif = NotificationService()
        success = True
        reason = None

        # Resolve client name for {{name}} placeholder
        client_name = ""
        if payload.recipient_client_id:
            async with AsyncSessionLocal() as _s:
                _c = (await _s.execute(
                    sa_select(Client).where(Client.id == payload.recipient_client_id)
                )).scalar_one_or_none()
                if _c:
                    client_name = _c.display_name

        def _resolve(text: str) -> str:
            if not text:
                return text
            return (text
                    .replace("{{name}}", client_name)
                    .replace("{{ name }}", client_name)
                    .replace("{name}", client_name))

        resolved_body = _resolve(payload.body)
        resolved_subject = _resolve(payload.subject or "Message")

        try:
            if payload.channel == ChannelType.EMAIL:
                await notif.send_email(payload.recipient_address, resolved_subject, resolved_body)
            elif payload.channel == ChannelType.SMS:
                await notif.send_sms(payload.recipient_address, resolved_body)
            elif payload.channel == ChannelType.WHATSAPP:
                await notif.send_whatsapp(payload.recipient_address, resolved_body)
        except Exception as e:
            success = False
            reason = str(e)

        async with AsyncSessionLocal() as session:
            from sqlalchemy import select as sa_select
            result = await session.execute(sa_select(CommunicationLog).where(CommunicationLog.id == log_id))
            entry = result.scalar_one_or_none()
            if entry:
                entry.status = MessageStatus.SENT if success else MessageStatus.FAILED
                entry.sent_at = datetime.now(timezone.utc) if success else None
                entry.failed_reason = reason
                await session.commit()

    background_tasks.add_task(_send_and_update)
    return success_response({"log_id": str(log_id)}, "Message queued for delivery")


# ── Bulk send ─────────────────────────────────────────────────────────────────
@router.post("/bulk-send")
async def bulk_send(
    payload: BulkMessageRequest,
    background_tasks: BackgroundTasks,
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    from app.models.client import Client
    from sqlalchemy import select
    stmt = select(Client).where(
        Client.tenant_id == tenant_id,
        Client.id.in_(payload.client_ids),
        Client.is_deleted == False,
    )
    clients = (await db.execute(stmt)).scalars().all()

    repo = BaseRepository(CommunicationLog, db)
    notif = NotificationService()
    queued = 0
    log_ids = []

    for client in clients:
        recipient = client.email if payload.channel == ChannelType.EMAIL else client.phone
        if not recipient:
            continue

        # Personalize message
        body = payload.body.replace("{{name}}", client.display_name)
        subject = (payload.subject or "").replace("{{name}}", client.display_name)

        log = await repo.create(
            tenant_id=tenant_id,
            channel=payload.channel,
            status=MessageStatus.QUEUED,
            recipient_address=recipient,
            subject=subject or None,
            body=body,
            sent_by=current_user.id,
            recipient_client_id=client.id,
            template_id=payload.template_id,
        )
        log_ids.append(log.id)
        queued += 1

        if payload.channel == ChannelType.EMAIL:
            background_tasks.add_task(notif.send_email, recipient, subject or "Message", body)
        elif payload.channel == ChannelType.SMS:
            background_tasks.add_task(notif.send_sms, recipient, body)
        elif payload.channel == ChannelType.WHATSAPP:
            background_tasks.add_task(notif.send_whatsapp, recipient, body)

    return success_response({"queued": queued, "log_ids": [str(i) for i in log_ids]},
                            f"Bulk message queued for {queued} clients")


# ── Logs ──────────────────────────────────────────────────────────────────────
@router.get("/logs")
async def list_message_logs(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    channel: Optional[str] = None,
    status: Optional[str] = None,
    client_id: Optional[UUID] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    search: Optional[str] = None,
):
    from sqlalchemy import select, func
    from app.models.client import Client
    from app.models.user import User as UserModel

    stmt = select(CommunicationLog).where(
        CommunicationLog.tenant_id == tenant_id,
        CommunicationLog.is_deleted == False,
    )
    if channel:
        stmt = stmt.where(CommunicationLog.channel == channel)
    if status:
        stmt = stmt.where(CommunicationLog.status == status)
    if client_id:
        stmt = stmt.where(CommunicationLog.recipient_client_id == client_id)
    if date_from:
        stmt = stmt.where(CommunicationLog.created_at >= datetime.fromisoformat(date_from))
    if date_to:
        stmt = stmt.where(CommunicationLog.created_at <= datetime.fromisoformat(date_to))
    if search:
        stmt = stmt.where(
            CommunicationLog.recipient_address.ilike(f"%{search}%") |
            CommunicationLog.body.ilike(f"%{search}%") |
            CommunicationLog.subject.ilike(f"%{search}%")
        )

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    stmt = stmt.order_by(CommunicationLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    logs = (await db.execute(stmt)).scalars().all()

    # Batch-load client names + sender names
    client_ids = list({l.recipient_client_id for l in logs if l.recipient_client_id})
    client_map: dict[str, str] = {}
    if client_ids:
        rows = (await db.execute(select(Client.id, Client.display_name).where(Client.id.in_(client_ids)))).all()
        client_map = {str(r.id): r.display_name for r in rows}

    sender_ids = list({l.sent_by for l in logs if l.sent_by})
    sender_map: dict[str, str] = {}
    if sender_ids:
        rows = (await db.execute(select(UserModel.id, UserModel.full_name).where(UserModel.id.in_(sender_ids)))).all()
        sender_map = {str(r.id): r.full_name for r in rows}

    items = [{
        "id": str(l.id),
        "channel": l.channel,
        "status": l.status,
        "recipient_address": l.recipient_address,
        "client_name": client_map.get(str(l.recipient_client_id), None) if l.recipient_client_id else None,
        "subject": l.subject,
        "body": l.body,
        "sent_by_name": sender_map.get(str(l.sent_by), "System") if l.sent_by else "System",
        "sent_at": l.sent_at.isoformat() if l.sent_at else None,
        "failed_reason": l.failed_reason,
        "retry_count": l.retry_count,
        "delivery_status": l.delivery_status,
        "created_at": l.created_at.isoformat() if l.created_at else None,
    } for l in logs]

    return success_response({"items": items, "total": total, "page": page, "page_size": page_size})


# ── Retry failed message ──────────────────────────────────────────────────────
@router.post("/{log_id}/retry")
async def retry_message(
    log_id: UUID,
    background_tasks: BackgroundTasks,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    from sqlalchemy import select
    stmt = select(CommunicationLog).where(
        CommunicationLog.id == log_id,
        CommunicationLog.tenant_id == tenant_id,
        CommunicationLog.is_deleted == False,
    )
    log = (await db.execute(stmt)).scalar_one_or_none()
    if not log:
        raise NotFoundError("Message log not found")
    if log.status not in (MessageStatus.FAILED, MessageStatus.QUEUED):
        from app.core.exceptions import BadRequestError
        raise BadRequestError("Only failed or queued messages can be retried")

    log.status = MessageStatus.QUEUED
    log.retry_count = (log.retry_count or 0) + 1
    log.failed_reason = None
    await db.flush()

    notif = NotificationService()
    channel = log.channel
    recipient = log.recipient_address
    subject = log.subject
    body = log.body
    log_id_val = log.id

    async def _retry_send():
        from app.db.session import AsyncSessionLocal
        success = True
        reason = None
        try:
            if channel == ChannelType.EMAIL:
                await notif.send_email(recipient, subject or "Message", body)
            elif channel == ChannelType.SMS:
                await notif.send_sms(recipient, body)
            elif channel == ChannelType.WHATSAPP:
                await notif.send_whatsapp(recipient, body)
        except Exception as e:
            success = False
            reason = str(e)

        async with AsyncSessionLocal() as session:
            from sqlalchemy import select as sa_select
            result = await session.execute(sa_select(CommunicationLog).where(CommunicationLog.id == log_id_val))
            entry = result.scalar_one_or_none()
            if entry:
                entry.status = MessageStatus.SENT if success else MessageStatus.FAILED
                entry.sent_at = datetime.now(timezone.utc) if success else None
                entry.failed_reason = reason
                await session.commit()

    background_tasks.add_task(_retry_send)
    return success_response({"log_id": str(log_id)}, "Message retry queued")


# ── Notifications ─────────────────────────────────────────────────────────────
@router.get("/notifications")
async def list_notifications(
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
    unread_only: bool = Query(False),
    notification_type: Optional[str] = Query(None),
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    from sqlalchemy import select as sa_select

    is_super_admin = current_user.role == "super_admin"

    if is_super_admin:
        # Platform super admin sees broadcast notifications sent to all admins
        # Use raw SQL to avoid ORM selecting is_deleted/deleted_at which don't exist in this table
        from sqlalchemy import text
        count_row = (await db.execute(text("SELECT COUNT(*) FROM global_broadcasts"))).scalar_one()
        offset = (page - 1) * page_size
        rows = (await db.execute(text(
            "SELECT id, message, push_alert, sent_at, recipient_count, created_at "
            "FROM global_broadcasts ORDER BY sent_at DESC NULLS LAST "
            f"LIMIT {page_size} OFFSET {offset}"
        ))).fetchall()
        data = [{
            "id": str(row.id),
            "title": "Platform Broadcast",
            "body": row.message,
            "is_read": True,
            "notification_type": "broadcast",
            "created_at": row.sent_at.isoformat() if row.sent_at else row.created_at.isoformat(),
            "recipient_count": row.recipient_count,
        } for row in rows]
        return success_response({"items": data, "total": count_row, "unread": 0})

    repo = BaseRepository(Notification, db)
    filters = {"user_id": current_user.id}
    if unread_only:
        filters["is_read"] = False
    if notification_type:
        filters["notification_type"] = notification_type
    items, total = await repo.list(tenant_id=tenant_id, page=page, page_size=page_size, filters=filters)
    data = [{
        "id": str(n.id), "title": n.title, "body": n.body,
        "is_read": n.is_read, "notification_type": n.notification_type,
        "created_at": n.created_at.isoformat(),
    } for n in items]
    return success_response({"items": data, "total": total, "unread": sum(1 for n in items if not n.is_read)})


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: UUID,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    repo = BaseRepository(Notification, db)
    notif = await repo.update(notification_id, tenant_id, is_read=True, read_at=datetime.now(timezone.utc))
    if not notif:
        raise NotFoundError("Notification not found")
    return success_response(message="Marked as read")


@router.post("/notifications/read-all")
async def mark_all_read(
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    from sqlalchemy import update as sa_update
    await db.execute(
        sa_update(Notification)
        .where(Notification.user_id == current_user.id, Notification.tenant_id == tenant_id, Notification.is_read == False)
        .values(is_read=True, read_at=datetime.now(timezone.utc))
    )
    return success_response(message="All notifications marked as read")


# ── WhatsApp Bot ──────────────────────────────────────────────────────────────
class WhatsAppBotWebhook(BaseModel):
    from_number: str
    message: str
    message_id: Optional[str] = None
    timestamp: Optional[str] = None


@router.post("/whatsapp-bot/webhook")
async def whatsapp_bot_webhook(
    payload: WhatsAppBotWebhook,
    background_tasks: BackgroundTasks,
    db: DBSession, tenant_id: TenantID,
):
    from app.core.logging import logger
    from app.core.config import settings
    logger.info(f"WhatsApp bot from {payload.from_number}: {payload.message[:50]}")

    reply: str

    # ── LLM path (OpenAI) ─────────────────────────────────────────────────────
    if settings.OPENAI_API_KEY:
        try:
            import httpx
            system_prompt = (
                "You are a helpful assistant for a professional services firm using the Universal Practice Management Platform. "
                "You help clients with queries about their invoices, tasks, documents, and compliance status. "
                "Be concise, professional, and friendly. If you cannot answer, ask them to log in to the client portal."
            )
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                    json={
                        "model": "gpt-3.5-turbo",
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": payload.message},
                        ],
                        "max_tokens": 200,
                        "temperature": 0.7,
                    },
                )
                resp.raise_for_status()
                reply = resp.json()["choices"][0]["message"]["content"].strip()
        except Exception as e:
            logger.warning(f"OpenAI WhatsApp bot failed, falling back to rules: {e}")
            reply = _rule_based_reply(payload.message)
    else:
        reply = _rule_based_reply(payload.message)

    notif = NotificationService()
    background_tasks.add_task(notif.send_whatsapp, payload.from_number, reply)
    return success_response({"from": payload.from_number, "reply": reply}, "WhatsApp bot response queued")


def _rule_based_reply(message: str) -> str:
    msg_lower = message.lower().strip()
    if any(w in msg_lower for w in ["invoice", "bill", "payment", "due"]):
        return "Hi! To check your invoices and payments, please log in to your client portal or reply with your invoice number."
    elif any(w in msg_lower for w in ["task", "status", "work", "update"]):
        return "Hi! For task updates, please log in to your client portal. Our team will also reach out to you shortly."
    elif any(w in msg_lower for w in ["document", "doc", "file", "certificate"]):
        return "Hi! To access your documents, please log in to your client portal."
    elif any(w in msg_lower for w in ["hello", "hi", "hey", "namaste"]):
        return "Hello! Welcome. How can I help you today? You can ask about invoices, tasks, or documents."
    else:
        return "Thank you for your message. Our team will get back to you shortly."


# ── WhatsApp Templates ────────────────────────────────────────────────────────

class WhatsAppTemplateCreate(BaseModel):
    name: str
    category: Optional[str] = "UTILITY"
    language: str = "en"
    body: str
    variables: Optional[list[str]] = None  # list of variable names e.g. ["client_name", "amount"]
    header_text: Optional[str] = None
    footer_text: Optional[str] = None


@router.get("/whatsapp-templates")
async def list_whatsapp_templates(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.communication import WhatsAppTemplate
    stmt = select(WhatsAppTemplate).where(
        WhatsAppTemplate.tenant_id == tenant_id,
        WhatsAppTemplate.is_deleted == False,
    ).order_by(WhatsAppTemplate.created_at.desc())
    templates = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(t.id), "name": t.name, "category": t.category,
        "language": t.language, "body": t.body, "variables": t.variables,
        "approval_status": t.approval_status, "template_id": t.template_id,
        "header_text": t.header_text, "footer_text": t.footer_text,
        "created_at": t.created_at.isoformat(),
    } for t in templates])


@router.post("/whatsapp-templates", status_code=201)
async def create_whatsapp_template(payload: WhatsAppTemplateCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from app.models.communication import WhatsAppTemplate
    template = WhatsAppTemplate(
        tenant_id=tenant_id,
        created_by=current_user.id,
        **payload.model_dump(),
    )
    db.add(template)
    await db.flush()
    return success_response({"id": str(template.id), "name": template.name}, "Template created")


@router.patch("/whatsapp-templates/{template_id}")
async def update_whatsapp_template(template_id: UUID, payload: WhatsAppTemplateCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.communication import WhatsAppTemplate
    stmt = select(WhatsAppTemplate).where(WhatsAppTemplate.id == template_id, WhatsAppTemplate.tenant_id == tenant_id, WhatsAppTemplate.is_deleted == False)
    template = (await db.execute(stmt)).scalar_one_or_none()
    if not template:
        raise NotFoundError("Template not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(template, k, v)
    template.approval_status = "pending"  # reset on edit
    await db.flush()
    return success_response({"id": str(template.id)}, "Template updated")


@router.delete("/whatsapp-templates/{template_id}", status_code=204)
async def delete_whatsapp_template(template_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.communication import WhatsAppTemplate
    stmt = select(WhatsAppTemplate).where(WhatsAppTemplate.id == template_id, WhatsAppTemplate.tenant_id == tenant_id, WhatsAppTemplate.is_deleted == False)
    template = (await db.execute(stmt)).scalar_one_or_none()
    if not template:
        raise NotFoundError("Template not found")
    template.is_deleted = True
    await db.flush()


# ── HTML Email Templates (Jinja2) ─────────────────────────────────────────────

class EmailTemplateCreate(BaseModel):
    name: str
    subject: str
    html_body: str
    template_type: Optional[str] = "custom"  # invoice, reminder, welcome, custom
    variables: Optional[list[str]] = None  # list of variable names e.g. ["client_name", "invoice_number"]


@router.get("/email-templates")
async def list_email_templates(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.communication import EmailTemplate
    stmt = select(EmailTemplate).where(
        EmailTemplate.tenant_id == tenant_id,
        EmailTemplate.is_deleted == False,
    ).order_by(EmailTemplate.created_at.desc())
    templates = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(t.id), "name": t.name, "subject": t.subject,
        "template_type": t.template_type, "variables": t.variables,
        "html_body": t.html_body, "created_at": t.created_at.isoformat(),
    } for t in templates])


@router.post("/email-templates", status_code=201)
async def create_email_template(payload: EmailTemplateCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from app.models.communication import EmailTemplate
    template = EmailTemplate(tenant_id=tenant_id, created_by=current_user.id, **payload.model_dump())
    db.add(template)
    await db.flush()
    return success_response({"id": str(template.id), "name": template.name}, "Email template created")


@router.patch("/email-templates/{template_id}")
async def update_email_template(template_id: UUID, payload: EmailTemplateCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.communication import EmailTemplate
    stmt = select(EmailTemplate).where(EmailTemplate.id == template_id, EmailTemplate.tenant_id == tenant_id, EmailTemplate.is_deleted == False)
    template = (await db.execute(stmt)).scalar_one_or_none()
    if not template:
        raise NotFoundError("Template not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(template, k, v)
    await db.flush()
    return success_response({"id": str(template.id)}, "Template updated")


@router.delete("/email-templates/{template_id}", status_code=204)
async def delete_email_template(template_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.communication import EmailTemplate
    stmt = select(EmailTemplate).where(EmailTemplate.id == template_id, EmailTemplate.tenant_id == tenant_id, EmailTemplate.is_deleted == False)
    template = (await db.execute(stmt)).scalar_one_or_none()
    if not template:
        raise NotFoundError("Template not found")
    template.is_deleted = True
    await db.flush()


@router.post("/email-templates/{template_id}/preview")
async def preview_email_template(
    template_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    variables: Optional[dict] = None,
):
    """Render a Jinja2 email template with sample variables."""
    from sqlalchemy import select
    from app.models.communication import EmailTemplate
    try:
        from jinja2 import Environment, BaseLoader
    except ImportError:
        from app.core.exceptions import BadRequestError
        raise BadRequestError("jinja2 not installed")

    stmt = select(EmailTemplate).where(EmailTemplate.id == template_id, EmailTemplate.tenant_id == tenant_id, EmailTemplate.is_deleted == False)
    template = (await db.execute(stmt)).scalar_one_or_none()
    if not template:
        raise NotFoundError("Template not found")

    env = Environment(loader=BaseLoader())
    rendered_html = env.from_string(template.html_body).render(**(variables or {}))
    rendered_subject = env.from_string(template.subject).render(**(variables or {}))
    return success_response({"subject": rendered_subject, "html_body": rendered_html})


# ── Delivery Status Webhooks (SendGrid / MSG91) ───────────────────────────────

@router.post("/webhooks/sendgrid")
async def sendgrid_delivery_webhook(request: Request, db: DBSession):
    """
    SendGrid event webhook — updates CommunicationLog delivery status.
    Events: delivered, bounce, open, click, unsubscribe, spam_report.
    """
    from fastapi import Request as FastAPIRequest
    import json
    body = await request.body()
    try:
        events = json.loads(body)
    except Exception:
        return {"success": False, "error": "Invalid JSON"}

    if not isinstance(events, list):
        events = [events]

    from sqlalchemy import select, update as sa_update
    for event in events:
        sg_event = event.get("event", "")
        message_id = event.get("sg_message_id", "").split(".")[0]
        email = event.get("email", "")

        status_map = {
            "delivered": "delivered",
            "bounce": "failed",
            "dropped": "failed",
            "deferred": "queued",
            "open": "opened",
            "click": "clicked",
            "unsubscribe": "unsubscribed",
            "spam_report": "spam",
        }
        new_status = status_map.get(sg_event)
        if not new_status or not email:
            continue

        await db.execute(
            sa_update(CommunicationLog)
            .where(
                CommunicationLog.recipient_address == email,
                CommunicationLog.is_deleted == False,
            )
            .values(delivery_status=new_status)
        )

        # Handle unsubscribes
        if sg_event == "unsubscribe":
            from app.models.communication import UnsubscribeList
            existing = (await db.execute(
                select(UnsubscribeList).where(UnsubscribeList.email == email)
            )).scalar_one_or_none()
            if not existing:
                db.add(UnsubscribeList(email=email, source="sendgrid_webhook"))

    await db.flush()
    return {"success": True}


@router.post("/webhooks/msg91")
async def msg91_delivery_webhook(request: Request, db: DBSession):
    """MSG91 SMS delivery report webhook."""
    import json
    from sqlalchemy import update as sa_update
    body = await request.body()
    try:
        data = json.loads(body)
    except Exception:
        return {"success": False}

    phone = data.get("mobile", "")
    status = data.get("status", "")
    status_map = {"1": "delivered", "2": "failed", "3": "queued", "9": "failed"}
    new_status = status_map.get(str(status))

    if phone and new_status:
        await db.execute(
            sa_update(CommunicationLog)
            .where(
                CommunicationLog.recipient_address == phone,
                CommunicationLog.channel == ChannelType.SMS,
                CommunicationLog.is_deleted == False,
            )
            .values(delivery_status=new_status)
        )
        await db.flush()

    return {"success": True}


# ── Unsubscribe Management ────────────────────────────────────────────────────

@router.get("/unsubscribes")
async def list_unsubscribes(db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.communication import UnsubscribeList
    stmt = select(UnsubscribeList).where(UnsubscribeList.is_deleted == False).order_by(UnsubscribeList.created_at.desc())
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(u.id), "email": u.email, "phone": u.phone,
        "source": u.source, "created_at": u.created_at.isoformat(),
    } for u in items])


class UnsubscribeRequest(BaseModel):
    email: Optional[str] = None
    phone: Optional[str] = None
    source: str = "manual"


@router.post("/unsubscribes", status_code=201)
async def add_unsubscribe(payload: UnsubscribeRequest, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.communication import UnsubscribeList
    if not payload.email and not payload.phone:
        from app.core.exceptions import BadRequestError
        raise BadRequestError("email or phone required")
    existing = (await db.execute(
        select(UnsubscribeList).where(
            (UnsubscribeList.email == payload.email) if payload.email else (UnsubscribeList.phone == payload.phone)
        )
    )).scalar_one_or_none()
    if existing:
        return success_response({"id": str(existing.id)}, "Already unsubscribed")
    entry = UnsubscribeList(email=payload.email, phone=payload.phone, source=payload.source)
    db.add(entry)
    await db.flush()
    return success_response({"id": str(entry.id)}, "Added to unsubscribe list")


@router.delete("/unsubscribes/{unsub_id}", status_code=204)
async def remove_unsubscribe(unsub_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.communication import UnsubscribeList
    entry = (await db.execute(select(UnsubscribeList).where(UnsubscribeList.id == unsub_id))).scalar_one_or_none()
    if not entry:
        raise NotFoundError("Entry not found")
    entry.is_deleted = True
    await db.flush()


# ── Public unsubscribe link (no auth) ─────────────────────────────────────────
@router.get("/unsubscribe")
async def public_unsubscribe(email: str, db: DBSession):
    """One-click unsubscribe link embedded in emails."""
    from sqlalchemy import select
    from app.models.communication import UnsubscribeList
    existing = (await db.execute(
        select(UnsubscribeList).where(UnsubscribeList.email == email, UnsubscribeList.is_deleted == False)
    )).scalar_one_or_none()
    if not existing:
        db.add(UnsubscribeList(email=email, source="email_link"))
        await db.flush()
    from fastapi.responses import HTMLResponse
    return HTMLResponse(
        content="<html><body style='font-family:sans-serif;text-align:center;padding:60px'>"
                "<h2>✓ Unsubscribed</h2><p>You have been removed from our mailing list.</p></body></html>"
    )
