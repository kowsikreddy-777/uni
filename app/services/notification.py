from app.core.config import settings
from app.core.logging import logger


# ── Professional animated HTML email base ─────────────────────────────────────

_BASE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta http-equiv="X-UA-Compatible" content="IE=edge">
<title>{title}</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ font-family:'Inter',Arial,sans-serif; background:#F0F4FF; margin:0; padding:0; -webkit-font-smoothing:antialiased; }}
  .wrapper {{ background:#F0F4FF; padding:40px 16px; }}
  .container {{ max-width:600px; margin:0 auto; background:#ffffff; border-radius:16px; overflow:hidden; box-shadow:0 8px 40px rgba(79,70,229,0.12); }}

  /* Header */
  .header {{ background:linear-gradient(135deg,#4F46E5 0%,#7C3AED 50%,#2563EB 100%); padding:40px 40px 32px; text-align:center; position:relative; overflow:hidden; }}
  .header::before {{ content:''; position:absolute; top:-60px; right:-60px; width:200px; height:200px; background:rgba(255,255,255,0.06); border-radius:50%; }}
  .header::after {{ content:''; position:absolute; bottom:-80px; left:-40px; width:240px; height:240px; background:rgba(255,255,255,0.04); border-radius:50%; }}
  .logo-wrap {{ display:inline-flex; align-items:center; gap:10px; margin-bottom:20px; }}
  .logo-icon {{ width:40px; height:40px; background:rgba(255,255,255,0.2); border-radius:10px; display:inline-flex; align-items:center; justify-content:center; font-size:20px; }}
  .logo-text {{ color:rgba(255,255,255,0.9); font-size:14px; font-weight:600; letter-spacing:0.5px; }}
  .header h1 {{ color:#ffffff; font-size:26px; font-weight:700; line-height:1.3; position:relative; z-index:1; }}
  .header-sub {{ color:rgba(255,255,255,0.75); font-size:14px; margin-top:8px; position:relative; z-index:1; }}

  /* Divider accent */
  .accent-bar {{ height:4px; background:linear-gradient(90deg,#4F46E5,#7C3AED,#EC4899,#F59E0B); }}

  /* Body */
  .body {{ padding:36px 40px; color:#374151; line-height:1.7; font-size:15px; }}
  .body p {{ margin-bottom:16px; }}
  .greeting {{ font-size:17px; font-weight:600; color:#1F2937; margin-bottom:20px; }}

  /* Info card */
  .card {{ background:#F8F7FF; border:1px solid #E5E7EB; border-left:4px solid #4F46E5; border-radius:10px; padding:20px 24px; margin:24px 0; }}
  .card-row {{ display:flex; justify-content:space-between; align-items:center; padding:8px 0; border-bottom:1px solid #E9E7FF; }}
  .card-row:last-child {{ border-bottom:none; }}
  .card-label {{ color:#6B7280; font-size:13px; font-weight:500; }}
  .card-value {{ color:#1F2937; font-size:14px; font-weight:600; }}

  /* Amount highlight */
  .amount-box {{ background:linear-gradient(135deg,#EEF2FF,#F5F3FF); border:1px solid #C7D2FE; border-radius:12px; padding:20px 24px; text-align:center; margin:24px 0; }}
  .amount-label {{ color:#6B7280; font-size:12px; font-weight:500; text-transform:uppercase; letter-spacing:1px; margin-bottom:6px; }}
  .amount-value {{ color:#4F46E5; font-size:32px; font-weight:700; }}

  /* CTA Button */
  .btn-wrap {{ text-align:center; margin:28px 0 8px; }}
  .btn {{ display:inline-block; background:linear-gradient(135deg,#4F46E5,#7C3AED); color:#ffffff !important; padding:14px 36px; border-radius:50px; text-decoration:none; font-weight:600; font-size:15px; letter-spacing:0.3px; box-shadow:0 4px 15px rgba(79,70,229,0.35); }}

  /* Message box (for compose emails) */
  .message-box {{ background:#FAFAFA; border:1px solid #E5E7EB; border-radius:10px; padding:20px 24px; margin:20px 0; white-space:pre-wrap; font-size:15px; line-height:1.7; color:#374151; }}

  /* Badge */
  .badge {{ display:inline-block; padding:4px 12px; border-radius:20px; font-size:12px; font-weight:600; }}
  .badge-green {{ background:#D1FAE5; color:#065F46; }}
  .badge-red {{ background:#FEE2E2; color:#991B1B; }}
  .badge-blue {{ background:#DBEAFE; color:#1E40AF; }}
  .badge-purple {{ background:#EDE9FE; color:#5B21B6; }}

  /* Divider */
  .divider {{ border:none; border-top:1px solid #F3F4F6; margin:24px 0; }}

  /* Footer */
  .footer {{ background:#F9FAFB; border-top:1px solid #F3F4F6; padding:24px 40px; text-align:center; }}
  .footer-brand {{ font-size:13px; font-weight:600; color:#4F46E5; margin-bottom:6px; }}
  .footer-text {{ font-size:12px; color:#9CA3AF; line-height:1.6; }}
  .footer-links {{ margin-top:12px; }}
  .footer-links a {{ color:#9CA3AF; font-size:11px; text-decoration:none; margin:0 8px; }}
  .footer-links a:hover {{ color:#4F46E5; }}

  @media (max-width:600px) {{
    .body {{ padding:24px 20px; }}
    .header {{ padding:28px 20px 24px; }}
    .footer {{ padding:20px; }}
    .header h1 {{ font-size:22px; }}
    .amount-value {{ font-size:26px; }}
  }}
</style>
</head>
<body>
<div class="wrapper">
  <div class="container">
    <div class="header">
      <div class="logo-wrap">
        <span class="logo-icon">⚡</span>
        <span class="logo-text">{firm_name}</span>
      </div>
      <h1>{title}</h1>
      {header_sub}
    </div>
    <div class="accent-bar"></div>
    <div class="body">
      {body}
    </div>
    <div class="footer">
      <div class="footer-brand">{firm_name}</div>
      <div class="footer-text">
        This email was sent to you as a client of {firm_name}.<br>
        {footer_extra}
      </div>
      <div class="footer-links">
        <a href="{portal_url}">Client Portal</a> &bull;
        <a href="{unsubscribe_url}">Unsubscribe</a>
      </div>
    </div>
  </div>
</div>
</body>
</html>"""


def _wrap_body(title: str, body: str, firm_name: str = "PracticeManager",
               portal_url: str = "#", unsubscribe_url: str = "#",
               header_sub: str = "", footer_extra: str = "") -> str:
    return _BASE_HTML.format(
        title=title,
        body=body,
        firm_name=firm_name,
        portal_url=portal_url,
        unsubscribe_url=unsubscribe_url,
        header_sub=f'<p class="header-sub">{header_sub}</p>' if header_sub else "",
        footer_extra=footer_extra or f"&copy; {__import__('datetime').date.today().year} {firm_name}. All rights reserved.",
    )


def _compose_body(message: str, greeting: str = "") -> str:
    """Wrap a plain compose message in the styled message box."""
    greeting_html = f'<p class="greeting">{greeting}</p>' if greeting else ""
    return f"""{greeting_html}<div class="message-box">{message}</div>"""


TEMPLATES = {
    "invoice_sent": {
        "subject": "Invoice #{invoice_number} — {currency} {amount} due {due_date}",
        "title": "New Invoice",
        "header_sub": "Your invoice is ready for review",
        "body": """
            <p class="greeting">Hello, {client_name} 👋</p>
            <p>Please find your invoice details below. You can view and pay directly from your client portal.</p>
            <div class="amount-box">
              <div class="amount-label">Amount Due</div>
              <div class="amount-value">{currency} {amount}</div>
            </div>
            <div class="card">
              <div class="card-row"><span class="card-label">Invoice #</span><span class="card-value">{invoice_number}</span></div>
              <div class="card-row"><span class="card-label">Due Date</span><span class="card-value">{due_date}</span></div>
              <div class="card-row"><span class="card-label">Status</span><span class="badge badge-blue">Pending</span></div>
            </div>
            <div class="btn-wrap"><a href="{portal_url}" class="btn">View &amp; Pay Invoice →</a></div>
        """,
    },
    "invoice_overdue": {
        "subject": "⚠️ Overdue: Invoice #{invoice_number} — Action Required",
        "title": "Invoice Overdue",
        "header_sub": "Immediate attention required",
        "body": """
            <p class="greeting">Hello, {client_name}</p>
            <p>Your invoice <strong>#{invoice_number}</strong> was due on <strong>{due_date}</strong> and remains unpaid.</p>
            <div class="amount-box">
              <div class="amount-label">Overdue Amount</div>
              <div class="amount-value">{currency} {amount}</div>
            </div>
            <p>Please make payment at your earliest convenience to avoid any service interruption.</p>
            <div class="btn-wrap"><a href="{portal_url}" class="btn">Pay Now →</a></div>
        """,
    },
    "payment_received": {
        "subject": "✅ Payment Confirmed — {currency} {amount}",
        "title": "Payment Received",
        "header_sub": "Thank you for your payment",
        "body": """
            <p class="greeting">Thank you, {client_name}! 🎉</p>
            <p>We have successfully received your payment.</p>
            <div class="amount-box">
              <div class="amount-label">Amount Received</div>
              <div class="amount-value">{currency} {amount}</div>
            </div>
            <div class="card">
              <div class="card-row"><span class="card-label">Invoice #</span><span class="card-value">{invoice_number}</span></div>
              <div class="card-row"><span class="card-label">Status</span><span class="badge badge-green">Paid</span></div>
            </div>
            <div class="btn-wrap"><a href="{portal_url}" class="btn">View Receipt →</a></div>
        """,
    },
    "task_status_changed": {
        "subject": "Task Update: {task_title} → {new_status}",
        "title": "Task Status Updated",
        "header_sub": "Your task has been updated",
        "body": """
            <p class="greeting">Hello, {client_name}</p>
            <p>We have an update on one of your tasks:</p>
            <div class="card">
              <div class="card-row"><span class="card-label">Task</span><span class="card-value">{task_title}</span></div>
              <div class="card-row"><span class="card-label">New Status</span><span class="badge badge-purple">{new_status}</span></div>
            </div>
            <div class="btn-wrap"><a href="{portal_url}" class="btn">View Task →</a></div>
        """,
    },
    "document_shared": {
        "subject": "📄 New Document: {doc_name}",
        "title": "Document Shared",
        "header_sub": "A new document is available for you",
        "body": """
            <p class="greeting">Hello, {client_name}</p>
            <p>A new document has been shared with you and is ready to view in your portal.</p>
            <div class="card">
              <div class="card-row"><span class="card-label">Document</span><span class="card-value">{doc_name}</span></div>
              <div class="card-row"><span class="card-label">Status</span><span class="badge badge-green">Available</span></div>
            </div>
            <div class="btn-wrap"><a href="{portal_url}" class="btn">View Document →</a></div>
        """,
    },
    "compliance_completed": {
        "subject": "✅ Compliance Done: {compliance_title}",
        "title": "Compliance Completed",
        "header_sub": "Your compliance task is complete",
        "body": """
            <p class="greeting">Great news, {client_name}! ✅</p>
            <p>The following compliance task has been successfully completed:</p>
            <div class="card">
              <div class="card-row"><span class="card-label">Task</span><span class="card-value">{compliance_title}</span></div>
              <div class="card-row"><span class="card-label">Status</span><span class="badge badge-green">Completed</span></div>
            </div>
            <div class="btn-wrap"><a href="{portal_url}" class="btn">View Details →</a></div>
        """,
    },
    "payment_reminder": {
        "subject": "🔔 Reminder: Invoice #{invoice_number} due in {days_until_due} days",
        "title": "Payment Reminder",
        "header_sub": "Your invoice is due soon",
        "body": """
            <p class="greeting">Hello, {client_name}</p>
            <p>This is a friendly reminder that your invoice is coming up for payment.</p>
            <div class="amount-box">
              <div class="amount-label">Amount Due</div>
              <div class="amount-value">{currency} {amount}</div>
            </div>
            <div class="card">
              <div class="card-row"><span class="card-label">Invoice #</span><span class="card-value">{invoice_number}</span></div>
              <div class="card-row"><span class="card-label">Due In</span><span class="card-value">{days_until_due} days ({due_date})</span></div>
            </div>
            <div class="btn-wrap"><a href="{portal_url}" class="btn">Pay Now →</a></div>
        """,
    },
    "welcome": {
        "subject": "Welcome to {firm_name} 🎉",
        "title": "Welcome Aboard!",
        "header_sub": "Your client portal is ready",
        "body": """
            <p class="greeting">Welcome, {client_name}! 🎉</p>
            <p>We're thrilled to have you on board at <strong>{firm_name}</strong>. Your client portal is now active and ready to use.</p>
            <hr class="divider">
            <p>From your portal you can:</p>
            <div class="card">
              <div class="card-row"><span class="card-label">📄 Invoices</span><span class="card-value">View &amp; pay invoices</span></div>
              <div class="card-row"><span class="card-label">✅ Tasks</span><span class="card-value">Track work progress</span></div>
              <div class="card-row"><span class="card-label">📁 Documents</span><span class="card-value">Access shared files</span></div>
              <div class="card-row"><span class="card-label">💬 Messages</span><span class="card-value">Communicate with our team</span></div>
            </div>
            <div class="btn-wrap"><a href="{portal_url}" class="btn">Access Your Portal →</a></div>
        """,
    },
}


def render_email_template(template_key: str, variables: dict) -> tuple[str, str]:
    """Render a named email template. Returns (subject, html_body)."""
    tmpl = TEMPLATES.get(template_key, TEMPLATES["welcome"])
    firm_name = variables.get("firm_name", "PracticeManager")
    portal_url = variables.get("portal_url", "#")
    unsubscribe_url = variables.get("unsubscribe_url", "#")

    try:
        from jinja2 import Environment, BaseLoader
        env = Environment(loader=BaseLoader())
        subject = env.from_string(tmpl["subject"]).render(**variables)
        title = env.from_string(tmpl["title"]).render(**variables)
        header_sub = env.from_string(tmpl.get("header_sub", "")).render(**variables)
        body = env.from_string(tmpl["body"]).render(**variables)
    except Exception:
        subject = tmpl["subject"].format(**variables)
        title = tmpl["title"].format(**variables)
        header_sub = tmpl.get("header_sub", "").format(**variables)
        body = tmpl["body"].format(**variables)

    html = _wrap_body(
        title=title,
        body=body,
        firm_name=firm_name,
        portal_url=portal_url,
        unsubscribe_url=unsubscribe_url,
        header_sub=header_sub,
    )
    return subject, html


def render_compose_email(subject: str, message: str, recipient_name: str = "",
                         firm_name: str = "PracticeManager",
                         portal_url: str = "#", unsubscribe_url: str = "#") -> str:
    """Wrap a free-form compose message in the professional template."""
    greeting = f"Hello{', ' + recipient_name if recipient_name else ''} 👋"
    body = _compose_body(message, greeting)
    return _wrap_body(
        title=subject,
        body=body,
        firm_name=firm_name,
        portal_url=portal_url,
        unsubscribe_url=unsubscribe_url,
        header_sub="Message from " + firm_name,
    )




class NotificationService:
    """
    Abstraction layer over Email / SMS / WhatsApp.
    Swap providers without touching business logic.
    """

    async def send_email(self, to: str, subject: str, html_body: str, tenant_id: str | None = None):
        # If the body is plain text (not HTML), wrap it in the professional template
        is_html = html_body.strip().startswith("<")
        if not is_html:
            # Extract name from greeting if body starts with "Dear X," or "Hello X,"
            import re
            name_match = re.match(r'^(?:dear|hello|hi)\s+([^,\n]+)', html_body.strip(), re.IGNORECASE)
            recipient_name = name_match.group(1).strip() if name_match else ""
            html_body = render_compose_email(
                subject=subject,
                message=html_body,
                recipient_name=recipient_name,
                firm_name=settings.PROJECT_NAME,
                portal_url=getattr(settings, "PORTAL_URL", "#"),
                unsubscribe_url=f"{getattr(settings, 'API_BASE_URL', '#')}/api/v1/communications/unsubscribe?email={to}",
            )

        # ── White-label SMTP override ─────────────────────────────────────────
        smtp_config = None
        if tenant_id:
            try:
                from app.db.session import AsyncSessionLocal
                from app.models.tenant import TenantSMTPConfig
                from sqlalchemy import select
                async with AsyncSessionLocal() as _db:
                    result = await _db.execute(
                        select(TenantSMTPConfig).where(TenantSMTPConfig.tenant_id == tenant_id)
                    )
                    smtp_config = result.scalar_one_or_none()
            except Exception as e:
                logger.warning(f"Failed to fetch custom SMTP for tenant {tenant_id}: {e}")

        if smtp_config and smtp_config.host and smtp_config.username:
            try:
                import aiosmtplib
                from email.mime.multipart import MIMEMultipart
                from email.mime.text import MIMEText
                # Decrypt password if needed (placeholder for app.utils.encryption)
                pwd = smtp_config.password_encrypted or ""
                
                msg = MIMEMultipart("alternative")
                msg["Subject"] = subject
                msg["From"] = smtp_config.from_email or smtp_config.username
                msg["To"] = to
                msg.attach(MIMEText(html_body, "html"))
                
                await aiosmtplib.send(
                    msg,
                    hostname=smtp_config.host,
                    port=smtp_config.port,
                    username=smtp_config.username,
                    password=pwd,
                    start_tls=smtp_config.use_tls,
                )
                logger.info(f"Email sent via tenant custom SMTP: {tenant_id}")
                return
            except Exception as e:
                logger.error(f"Tenant custom SMTP failed for {tenant_id}: {e} — falling back to global")

        # ── Global SMTP/SendGrid Fallback ──────────────────────────────────────
        if settings.SENDGRID_API_KEY:
            try:
                import sendgrid
                from sendgrid.helpers.mail import Mail
                sg = sendgrid.SendGridAPIClient(api_key=settings.SENDGRID_API_KEY)
                message = Mail(from_email=settings.EMAIL_FROM, to_emails=to, subject=subject, html_content=html_body)
                sg.send(message)
                return
            except Exception as e:
                logger.error(f"SendGrid email failed: {e}")
                raise

        if settings.SMTP_HOST and settings.SMTP_USER:
            try:
                import aiosmtplib
                from email.mime.multipart import MIMEMultipart
                from email.mime.text import MIMEText
                msg = MIMEMultipart("alternative")
                msg["Subject"] = subject
                msg["From"] = settings.EMAIL_FROM or settings.SMTP_USER
                msg["To"] = to
                msg.attach(MIMEText(html_body, "html"))
                # aiosmtplib v2 uses start_tls, v3 uses start_tls too but kwarg differs
                send_kwargs: dict = dict(
                    hostname=settings.SMTP_HOST,
                    port=settings.SMTP_PORT,
                    username=settings.SMTP_USER,
                    password=settings.SMTP_PASSWORD,
                )
                if settings.SMTP_TLS:
                    send_kwargs["start_tls"] = True
                await aiosmtplib.send(msg, **send_kwargs)
                return
            except Exception as e:
                logger.error(f"SMTP email failed: {e}")
                raise

        logger.warning(f"[EMAIL NOT SENT] No email provider configured. To: {to} | Subject: {subject}")

    async def send_email_template(self, to: str, template_key: str, variables: dict, tenant_id: str | None = None):
        """Send a named HTML template email."""
        subject, html_body = render_email_template(template_key, variables)
        await self.send_email(to, subject, html_body, tenant_id=tenant_id)

    async def send_sms(self, phone: str, message: str, tenant_id: str | None = None):
        """
        Send SMS via MSG91. Deducts 1 credit from tenant.sms_credits if tenant_id provided.
        Falls back to mock log when MSG91_API_KEY is not configured.
        """
        # Deduct SMS credit (Practive parity: 1000 free credits on signup)
        if tenant_id:
            try:
                from app.db.session import AsyncSessionLocal
                from app.models.tenant import Tenant
                from sqlalchemy import select
                async with AsyncSessionLocal() as _db:
                    tenant_row = (await _db.execute(
                        select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
                    )).scalar_one_or_none()
                    if tenant_row is not None:
                        if (tenant_row.sms_credits or 0) <= 0:
                            logger.warning(f"[SMS] Tenant {tenant_id} has 0 credits — SMS not sent")
                            return
                        tenant_row.sms_credits = (tenant_row.sms_credits or 0) - 1
                        await _db.commit()
                        logger.debug(f"SMS credit deducted. Remaining: {tenant_row.sms_credits}")
            except Exception as e:
                logger.warning(f"SMS credit deduction failed (non-blocking): {e}")

        if not settings.MSG91_API_KEY:
            logger.warning(f"[SMS MOCK] To: {phone} | Message: {message}")
            return
        try:
            import httpx
            async with httpx.AsyncClient() as client:
                await client.post(
                    "https://api.msg91.com/api/v5/flow/",
                    json={"sender": settings.MSG91_SENDER_ID, "mobiles": phone, "message": message},
                    headers={"authkey": settings.MSG91_API_KEY},
                )
        except Exception as e:
            logger.error(f"SMS send failed: {e}")

    async def send_whatsapp(self, phone: str, message: str):
        if not settings.WHATSAPP_TOKEN:
            logger.warning(f"[WHATSAPP MOCK] To: {phone} | Message: {message}")
            return
        try:
            import httpx
            async with httpx.AsyncClient() as client:
                await client.post(
                    settings.WHATSAPP_API_URL,
                    json={"messaging_product": "whatsapp", "to": phone, "type": "text", "text": {"body": message}},
                    headers={"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"},
                )
        except Exception as e:
            logger.error(f"WhatsApp send failed: {e}")

    async def send_invoice_notification(self, invoice, client=None, tenant=None):
        """Send invoice via HTML email and WhatsApp."""
        client_obj = client or getattr(invoice, "client", None)
        tenant_obj = tenant or getattr(invoice, "tenant", None)

        variables = {
            "client_name": client_obj.display_name if client_obj else "Client",
            "invoice_number": invoice.invoice_number,
            "amount": f"{float(invoice.total_amount):,.2f}",
            "currency": invoice.currency or "INR",
            "due_date": invoice.due_date.strftime("%d %b %Y") if invoice.due_date else "N/A",
            "firm_name": tenant_obj.name if tenant_obj else "PracticeManager",
            "portal_url": getattr(settings, "PORTAL_URL", "#"),
            "unsubscribe_url": f"{getattr(settings, 'API_BASE_URL', '')}/api/v1/communications/unsubscribe?email={getattr(client_obj, 'email', '')}",
        }

        if client_obj and client_obj.email:
            await self.send_email_template(client_obj.email, "invoice_sent", variables, tenant_id=str(invoice.tenant_id))
        if client_obj and client_obj.phone:
            msg = f"Invoice #{invoice.invoice_number}: {invoice.currency} {float(invoice.total_amount):,.2f} due {variables['due_date']}. Pay at: {variables['portal_url']}"
            await self.send_whatsapp(client_obj.phone, msg)
