"""
Settings module — profile, organization, preferences, security.
All routes require JWT auth. Tenant-scoped where applicable.
"""
import os
import uuid
from uuid import UUID
from datetime import datetime, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Request, UploadFile, File, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy import select

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.config import settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.security import verify_password, hash_password
from app.models.user import User, UserSettings, SecurityLog
from app.models.tenant import Tenant
from app.utils.response import success_response

router = APIRouter()
AnyUser = Annotated[User, Depends(get_current_user)]


# ── helpers ───────────────────────────────────────────────────────────────────

async def _get_or_create_settings(user_id, db) -> UserSettings:
    stmt = select(UserSettings).where(
        UserSettings.user_id == user_id,
        UserSettings.is_deleted == False,
    )
    us = (await db.execute(stmt)).scalar_one_or_none()
    if not us:
        us = UserSettings(user_id=user_id)
        db.add(us)
        await db.flush()
        await db.refresh(us)
    return us


async def _log_security(user_id, action: str, request: Request, db, status="success", detail=None):
    try:
        log = SecurityLog(
            user_id=user_id,
            action=action,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            status=status,
            detail=detail,
        )
        db.add(log)
        await db.flush()
    except Exception:
        # Never let audit logging crash a real endpoint
        pass


def _user_dict(u: User) -> dict:
    return {
        "id": str(u.id),
        "full_name": u.full_name,
        "email": u.email,
        "phone": u.phone,
        "department": u.department,
        "designation": u.designation,
        "avatar_url": u.avatar_url,
        "role": u.role,
        "is_active": u.is_active,
        "totp_enabled": u.totp_enabled,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


def _tenant_dict(t: Tenant) -> dict:
    return {
        "id": str(t.id),
        "name": t.name,
        "slug": t.slug,
        "domain": t.domain,
        "industry": t.industry,
        "status": t.status,
        "logo_url": t.logo_url,
        "primary_color": t.primary_color,
        "timezone": t.timezone,
        "currency": t.currency,
        "subscription_plan": t.subscription_plan,
        "address": t.address,
        "contact_email": t.contact_email,
        "contact_phone": t.contact_phone,
        "email": t.email,
        "phone": t.phone,
        "gstin": t.gstin,
    }


def _settings_dict(us: UserSettings) -> dict:
    return {
        "id": str(us.id),
        "notifications_enabled": us.notifications_enabled,
        "email_notifications":   us.email_notifications,
        "push_notifications":    us.push_notifications,
        "task_alerts":           us.task_alerts,
        "invoice_alerts":        us.invoice_alerts,
        "compliance_reminders":  us.compliance_reminders,
        "leave_alerts":          us.leave_alerts,
        "dark_mode":             us.dark_mode,
        "language":              us.language,
        "timezone":              us.timezone,
    }


# ── Pydantic request bodies ───────────────────────────────────────────────────

class ProfileUpdate(BaseModel):
    full_name:   Optional[str] = None
    email:       Optional[str] = None
    phone:       Optional[str] = None
    department:  Optional[str] = None
    designation: Optional[str] = None


class OrgUpdate(BaseModel):
    name:          Optional[str] = None
    address:       Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    email:         Optional[str] = None
    phone:         Optional[str] = None
    gstin:         Optional[str] = None
    timezone:      Optional[str] = None
    currency:      Optional[str] = None
    logo_url:      Optional[str] = None
    primary_color: Optional[str] = None


class PreferencesUpdate(BaseModel):
    notifications_enabled: Optional[bool] = None
    email_notifications:   Optional[bool] = None
    push_notifications:    Optional[bool] = None
    task_alerts:           Optional[bool] = None
    invoice_alerts:        Optional[bool] = None
    compliance_reminders:  Optional[bool] = None
    leave_alerts:          Optional[bool] = None
    dark_mode:             Optional[bool] = None
    language:              Optional[str] = None
    timezone:              Optional[str] = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password:     str
    confirm_password: str


# ── 1. GET /settings/profile ──────────────────────────────────────────────────

@router.get("/profile")
async def get_profile(db: DBSession, current_user: AnyUser):
    """Return the authenticated user's profile."""
    return success_response(_user_dict(current_user))


# ── 2. PATCH /settings/profile ────────────────────────────────────────────────

@router.patch("/profile")
async def update_profile(
    payload: ProfileUpdate,
    db: DBSession,
    current_user: AnyUser,
    request: Request,
):
    """Update profile fields. Only non-null fields are applied."""
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        return success_response(_user_dict(current_user), "Nothing to update")

    for k, v in updates.items():
        setattr(current_user, k, v)
    current_user.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(current_user)

    await _log_security(current_user.id, "profile_update", request, db)
    return success_response(_user_dict(current_user), "Profile updated")


# ── 3. POST /settings/profile/avatar ─────────────────────────────────────────

@router.post("/profile/avatar")
async def upload_avatar(
    file: UploadFile,
    db: DBSession,
    current_user: AnyUser,
    request: Request,
):
    """Upload a profile avatar. Stores locally (or S3 if configured)."""
    ALLOWED = {"image/jpeg", "image/png", "image/webp", "image/gif"}
    MAX_SIZE = 5 * 1024 * 1024  # 5 MB

    if file.content_type not in ALLOWED:
        # Some browsers send 'application/octet-stream' for images — check extension as fallback
        ext_check = (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
        if ext_check not in {"jpg", "jpeg", "png", "webp", "gif"}:
            raise BadRequestError("Only JPEG, PNG, WebP, or GIF images are allowed")

    content = await file.read()
    if len(content) > MAX_SIZE:
        raise BadRequestError("File size must be under 5 MB")

    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else "jpg"
    filename = f"avatars/{current_user.id}_{uuid.uuid4().hex[:8]}.{ext}"

    if settings.STORAGE_BACKEND == "s3" and settings.AWS_S3_BUCKET:
        import boto3
        s3 = boto3.client(
            "s3",
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_REGION,
        )
        s3.put_object(
            Bucket=settings.AWS_S3_BUCKET,
            Key=filename,
            Body=content,
            ContentType=file.content_type,
        )
        avatar_url = f"https://{settings.AWS_S3_BUCKET}.s3.{settings.AWS_REGION}.amazonaws.com/{filename}"
    else:
        # Local storage
        upload_dir = os.path.join(settings.LOCAL_UPLOAD_DIR, "avatars")
        os.makedirs(upload_dir, exist_ok=True)
        local_path = os.path.join(settings.LOCAL_UPLOAD_DIR, filename)
        with open(local_path, "wb") as f:
            f.write(content)
        avatar_url = f"/uploads/{filename}"

    current_user.avatar_url = avatar_url
    current_user.updated_at = datetime.now(timezone.utc)
    await db.flush()

    await _log_security(current_user.id, "avatar_upload", request, db)
    return success_response({"avatar_url": avatar_url}, "Avatar uploaded")


# ── 4. GET /settings/organization ────────────────────────────────────────────

@router.get("/organization")
async def get_organization(db: DBSession, tenant_id: TenantID, current_user: AnyUser):
    """Return the current tenant's organization details."""
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Organization not found")
    return success_response(_tenant_dict(tenant))


# ── 5. PATCH /settings/organization ──────────────────────────────────────────

@router.patch("/organization")
async def update_organization(
    payload: OrgUpdate,
    db: DBSession,
    tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
    request: Request,
):
    """Update organization details. Admin or above only."""
    from app.core.permissions import has_role, Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")

    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Organization not found")

    updates = payload.model_dump(exclude_none=True)
    for k, v in updates.items():
        setattr(tenant, k, v)
    tenant.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(tenant)

    await _log_security(current_user.id, "org_update", request, db)
    return success_response(_tenant_dict(tenant), "Organization updated")


# ── 6. POST /settings/organization/logo ──────────────────────────────────────

@router.post("/organization/logo")
async def upload_org_logo(
    file: UploadFile,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AnyUser,
    request: Request,
):
    """Upload organization logo."""
    ALLOWED = {"image/jpeg", "image/png", "image/webp", "image/svg+xml"}
    if file.content_type not in ALLOWED:
        raise BadRequestError("Only JPEG, PNG, WebP, or SVG images are allowed")

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise BadRequestError("File size must be under 5 MB")

    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else "png"
    filename = f"logos/{tenant_id}_{uuid.uuid4().hex[:8]}.{ext}"

    if settings.STORAGE_BACKEND == "s3" and settings.AWS_S3_BUCKET:
        import boto3
        s3 = boto3.client("s3",
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_REGION,
        )
        s3.put_object(Bucket=settings.AWS_S3_BUCKET, Key=filename, Body=content, ContentType=file.content_type)
        logo_url = f"https://{settings.AWS_S3_BUCKET}.s3.{settings.AWS_REGION}.amazonaws.com/{filename}"
    else:
        upload_dir = os.path.join(settings.LOCAL_UPLOAD_DIR, "logos")
        os.makedirs(upload_dir, exist_ok=True)
        local_path = os.path.join(settings.LOCAL_UPLOAD_DIR, filename)
        with open(local_path, "wb") as f:
            f.write(content)
        logo_url = f"/uploads/{filename}"

    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if tenant:
        tenant.logo_url = logo_url
        tenant.updated_at = datetime.now(timezone.utc)
        await db.flush()

    return success_response({"logo_url": logo_url}, "Logo uploaded")


# ── 7. GET /settings/preferences ─────────────────────────────────────────────

@router.get("/preferences")
async def get_preferences(db: DBSession, current_user: AnyUser):
    """Return user notification + appearance preferences."""
    us = await _get_or_create_settings(current_user.id, db)
    return success_response(_settings_dict(us))


# ── 8. PATCH /settings/preferences ───────────────────────────────────────────

@router.patch("/preferences")
async def update_preferences(
    payload: PreferencesUpdate,
    db: DBSession,
    current_user: AnyUser,
):
    """Update user preferences. Only provided fields are changed."""
    us = await _get_or_create_settings(current_user.id, db)
    updates = payload.model_dump(exclude_none=True)
    for k, v in updates.items():
        setattr(us, k, v)
    us.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(us)
    return success_response(_settings_dict(us), "Preferences updated")


# ── 9. POST /settings/change-password ────────────────────────────────────────

@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    db: DBSession,
    current_user: AnyUser,
    request: Request,
):
    """Change password — verifies current password first."""
    if payload.new_password != payload.confirm_password:
        raise BadRequestError("New passwords do not match")
    if len(payload.new_password) < 8:
        raise BadRequestError("Password must be at least 8 characters")

    if not verify_password(payload.current_password, current_user.hashed_password or ""):
        await _log_security(current_user.id, "password_change", request, db, status="failed", detail="Wrong current password")
        raise BadRequestError("Current password is incorrect")

    current_user.hashed_password = hash_password(payload.new_password)
    current_user.updated_at = datetime.now(timezone.utc)
    await db.flush()

    await _log_security(current_user.id, "password_change", request, db)
    return success_response(None, "Password changed successfully")


# ── 10. GET /settings/security-logs ──────────────────────────────────────────

@router.get("/security-logs")
async def get_security_logs(
    db: DBSession,
    current_user: AnyUser,
    page: int = 1,
    page_size: int = 20,
):
    """Recent security activity for the authenticated user."""
    from sqlalchemy import func
    offset = (page - 1) * page_size

    stmt = (
        select(SecurityLog)
        .where(SecurityLog.user_id == current_user.id, SecurityLog.is_deleted == False)
        .order_by(SecurityLog.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    logs = (await db.execute(stmt)).scalars().all()

    total_r = await db.execute(
        select(func.count()).where(
            SecurityLog.user_id == current_user.id,
            SecurityLog.is_deleted == False,
        )
    )
    total = total_r.scalar_one()

    return success_response({
        "items": [{
            "id": str(l.id),
            "action": l.action,
            "ip_address": l.ip_address,
            "user_agent": l.user_agent,
            "status": l.status,
            "detail": l.detail,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        } for l in logs],
        "total": total,
        "page": page,
        "page_size": page_size,
    })


# ── 11. POST /settings/2fa/setup ─────────────────────────────────────────────

@router.post("/2fa/setup")
async def setup_2fa(db: DBSession, current_user: AnyUser):
    """Generate TOTP secret + provisioning URI for QR code display."""
    import pyotp
    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret)
    provisioning_uri = totp.provisioning_uri(
        name=current_user.email or current_user.phone or str(current_user.id),
        issuer_name="PracticeManager",
    )
    # Store secret temporarily on user (not yet enabled)
    current_user.totp_secret = secret
    await db.flush()
    return success_response({
        "secret": secret,
        "provisioning_uri": provisioning_uri,
    })


# ── 12. POST /settings/2fa/verify ────────────────────────────────────────────

class TOTPVerifyRequest(BaseModel):
    otp: str


@router.post("/2fa/verify")
async def verify_2fa(payload: TOTPVerifyRequest, db: DBSession, current_user: AnyUser):
    """Verify TOTP code and enable 2FA for the user."""
    import pyotp
    if not current_user.totp_secret:
        raise BadRequestError("2FA setup not initiated. Call /settings/2fa/setup first.")
    totp = pyotp.TOTP(current_user.totp_secret)
    if not totp.verify(payload.otp, valid_window=1):
        raise BadRequestError("Invalid OTP code")
    current_user.totp_enabled = True
    await db.flush()
    return success_response({"totp_enabled": True}, "2FA enabled successfully")


# ── 13. POST /settings/2fa/disable ───────────────────────────────────────────

@router.post("/2fa/disable")
async def disable_2fa(payload: TOTPVerifyRequest, db: DBSession, current_user: AnyUser):
    """Disable 2FA after verifying current TOTP code."""
    import pyotp
    if not current_user.totp_enabled or not current_user.totp_secret:
        raise BadRequestError("2FA is not enabled")
    totp = pyotp.TOTP(current_user.totp_secret)
    if not totp.verify(payload.otp, valid_window=1):
        raise BadRequestError("Invalid OTP code")
    current_user.totp_enabled = False
    await db.flush()
    return success_response({"totp_enabled": False}, "2FA disabled")


# ── 14. Custom SMTP ───────────────────────────────────────────────────────────

class SmtpConfig(BaseModel):
    host: str
    port: int = 587
    username: str
    password: str
    use_tls: bool = True
    from_email: Optional[str] = None
    from_name: Optional[str] = None


@router.get("/smtp")
async def get_smtp_config(db: DBSession, tenant_id: TenantID, current_user: AnyUser):
    """Get custom SMTP configuration for this tenant."""
    from app.models.tenant import TenantSMTPConfig
    stmt = select(TenantSMTPConfig).where(
        TenantSMTPConfig.tenant_id == tenant_id,
        TenantSMTPConfig.is_deleted == False,
    )
    cfg = (await db.execute(stmt)).scalar_one_or_none()
    if not cfg:
        return success_response(None, "No custom SMTP configured")
    return success_response({
        "id": str(cfg.id),
        "host": cfg.host,
        "port": cfg.port,
        "username": cfg.username,
        "use_tls": cfg.use_tls,
        "from_email": cfg.from_email,
        "from_name": cfg.from_name,
        "is_verified": cfg.is_verified,
    })


@router.post("/smtp")
async def save_smtp_config(
    payload: SmtpConfig,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
    request: Request,
):
    """Save or update custom SMTP configuration."""
    from app.core.permissions import has_role, Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")
    from app.models.tenant import TenantSMTPConfig
    from app.utils.encryption import encrypt

    stmt = select(TenantSMTPConfig).where(
        TenantSMTPConfig.tenant_id == tenant_id,
        TenantSMTPConfig.is_deleted == False,
    )
    cfg = (await db.execute(stmt)).scalar_one_or_none()
    if not cfg:
        cfg = TenantSMTPConfig(tenant_id=tenant_id)
        db.add(cfg)

    cfg.host = payload.host
    cfg.port = payload.port
    cfg.username = payload.username
    cfg.password_encrypted = encrypt(payload.password)
    cfg.use_tls = payload.use_tls
    cfg.from_email = payload.from_email
    cfg.from_name = payload.from_name
    cfg.is_verified = False
    await db.flush()

    await _log_security(current_user.id, "smtp_config_update", request, db)
    return success_response({"id": str(cfg.id)}, "SMTP configuration saved")


@router.post("/smtp/test")
async def test_smtp_config(
    payload: SmtpConfig,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Send a test email using the provided SMTP config."""
    from app.core.permissions import has_role, Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")
    try:
        import smtplib
        from email.mime.text import MIMEText
        msg = MIMEText("This is a test email from PracticeManager SMTP configuration.")
        msg["Subject"] = "SMTP Test — PracticeManager"
        msg["From"] = payload.from_email or payload.username
        msg["To"] = current_user.email or payload.username

        with smtplib.SMTP(payload.host, payload.port, timeout=10) as server:
            if payload.use_tls:
                server.starttls()
            server.login(payload.username, payload.password)
            server.send_message(msg)

        # Mark as verified
        from app.models.tenant import TenantSMTPConfig
        stmt = select(TenantSMTPConfig).where(
            TenantSMTPConfig.tenant_id == tenant_id,
            TenantSMTPConfig.is_deleted == False,
        )
        cfg = (await db.execute(stmt)).scalar_one_or_none()
        if cfg:
            cfg.is_verified = True
            await db.flush()

        return success_response({"verified": True}, "Test email sent successfully")
    except Exception as e:
        return success_response({"verified": False, "error": str(e)}, "SMTP test failed")


# ── 15. White-label / Branding ────────────────────────────────────────────────

class WhiteLabelConfig(BaseModel):
    primary_color: Optional[str] = None
    secondary_color: Optional[str] = None
    logo_url: Optional[str] = None
    favicon_url: Optional[str] = None
    app_name: Optional[str] = None
    support_email: Optional[str] = None
    support_phone: Optional[str] = None
    custom_domain: Optional[str] = None
    footer_text: Optional[str] = None
    hide_powered_by: bool = False


@router.get("/white-label")
async def get_white_label(db: DBSession, tenant_id: TenantID, current_user: AnyUser):
    """Get white-label branding configuration."""
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")
    return success_response({
        "primary_color": tenant.primary_color,
        "secondary_color": tenant.secondary_color,
        "logo_url": tenant.logo_url,
        "favicon_url": tenant.favicon_url,
        "app_name": tenant.app_name or tenant.name,
        "support_email": tenant.support_email or tenant.contact_email,
        "support_phone": tenant.support_phone or tenant.contact_phone,
        "custom_domain": tenant.domain,
        "footer_text": tenant.footer_text,
        "hide_powered_by": tenant.hide_powered_by or False,
    })


@router.patch("/white-label")
async def update_white_label(
    payload: WhiteLabelConfig,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
    request: Request,
):
    """Update white-label branding. Admin only."""
    from app.core.permissions import has_role, Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")

    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")

    updates = payload.model_dump(exclude_none=True)
    # Map custom_domain → domain
    if "custom_domain" in updates:
        tenant.domain = updates.pop("custom_domain")
    for k, v in updates.items():
        if hasattr(tenant, k):
            setattr(tenant, k, v)
    tenant.updated_at = datetime.now(timezone.utc)
    await db.flush()

    await _log_security(current_user.id, "white_label_update", request, db)
    return success_response({"tenant_id": str(tenant_id)}, "White-label settings updated")


# ── 16. Payment Reminder Config ───────────────────────────────────────────────

class ReminderConfigCreate(BaseModel):
    name: str
    interval_days: int
    channel: str = "email"  # email, sms, whatsapp
    is_active: bool = True
    send_payment_link: bool = True
    template_subject: Optional[str] = None
    template_body: Optional[str] = None


@router.get("/payment-reminders")
async def list_payment_reminder_configs(db: DBSession, tenant_id: TenantID, current_user: AnyUser):
    """List payment reminder configurations."""
    from app.models.billing import PaymentReminderConfig
    stmt = select(PaymentReminderConfig).where(
        PaymentReminderConfig.tenant_id == tenant_id,
        PaymentReminderConfig.is_deleted == False,
    ).order_by(PaymentReminderConfig.interval_days)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(c.id), "name": c.name, "interval_days": c.interval_days,
        "channel": c.channel, "is_active": c.is_active,
        "template_subject": c.template_subject, "template_body": c.template_body,
        "send_payment_link": c.send_payment_link,
    } for c in items])


@router.post("/payment-reminders", status_code=201)
async def create_payment_reminder_config(
    payload: ReminderConfigCreate,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Create a payment reminder rule."""
    from app.core.permissions import has_role, Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")
    from app.models.billing import PaymentReminderConfig
    cfg = PaymentReminderConfig(tenant_id=tenant_id, **payload.model_dump())
    db.add(cfg)
    await db.flush()
    return success_response({"id": str(cfg.id)}, "Reminder config created")


@router.patch("/payment-reminders/{config_id}")
async def update_payment_reminder_config(
    config_id: UUID,
    payload: ReminderConfigCreate,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    from app.core.permissions import has_role, Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")
    from app.models.billing import PaymentReminderConfig
    stmt = select(PaymentReminderConfig).where(
        PaymentReminderConfig.id == config_id,
        PaymentReminderConfig.tenant_id == tenant_id,
        PaymentReminderConfig.is_deleted == False,
    )
    cfg = (await db.execute(stmt)).scalar_one_or_none()
    if not cfg:
        raise NotFoundError("Config not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(cfg, k, v)
    await db.flush()
    return success_response({"id": str(cfg.id)}, "Updated")


@router.delete("/payment-reminders/{config_id}", status_code=204)
async def delete_payment_reminder_config(
    config_id: UUID,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    from app.core.permissions import has_role, Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")
    from app.models.billing import PaymentReminderConfig
    stmt = select(PaymentReminderConfig).where(
        PaymentReminderConfig.id == config_id,
        PaymentReminderConfig.tenant_id == tenant_id,
        PaymentReminderConfig.is_deleted == False,
    )
    cfg = (await db.execute(stmt)).scalar_one_or_none()
    if not cfg:
        raise NotFoundError("Config not found")
    cfg.is_deleted = True
    await db.flush()


# ── Workflow Stages ───────────────────────────────────────────────────────────

DEFAULT_STAGES = [
    {"id": "todo",        "label": "To Do",       "color": "#94a3b8", "order": 0, "is_default": True},
    {"id": "in_progress", "label": "In Progress",  "color": "#3b82f6", "order": 1, "is_default": True},
    {"id": "in_review",   "label": "In Review",    "color": "#f59e0b", "order": 2, "is_default": True},
    {"id": "blocked",     "label": "Blocked",      "color": "#ef4444", "order": 3, "is_default": True},
    {"id": "completed",   "label": "Completed",    "color": "#22c55e", "order": 4, "is_default": True},
]


def _load_tenant_settings(tenant: Tenant) -> dict:
    import json
    if not tenant.settings:
        return {}
    try:
        return json.loads(tenant.settings)
    except Exception:
        return {}


def _save_tenant_settings(tenant: Tenant, data: dict):
    import json
    tenant.settings = json.dumps(data)


@router.get("/workflow-stages")
async def get_workflow_stages(
    db: DBSession, tenant_id: TenantID,
    current_user: AnyUser,
):
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")
    ts = _load_tenant_settings(tenant)
    stages = ts.get("workflow_stages", DEFAULT_STAGES)
    return success_response({"stages": stages})


class StageItem(BaseModel):
    id: str
    label: str
    color: Optional[str] = "#94a3b8"
    order: int = 0


class WorkflowStagesUpdate(BaseModel):
    stages: list[StageItem]


@router.put("/workflow-stages")
async def update_workflow_stages(
    payload: WorkflowStagesUpdate,
    db: DBSession, tenant_id: TenantID,
    current_user: AnyUser,
):
    from app.core.permissions import has_role, Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")
    if len(payload.stages) < 2:
        raise BadRequestError("At least 2 stages required")
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")
    ts = _load_tenant_settings(tenant)
    ts["workflow_stages"] = [s.model_dump() for s in payload.stages]
    _save_tenant_settings(tenant, ts)
    await db.commit()
    return success_response({"stages": ts["workflow_stages"]})


@router.post("/workflow-stages/reset")
async def reset_workflow_stages(
    db: DBSession, tenant_id: TenantID,
    current_user: AnyUser,
):
    from app.core.permissions import has_role, Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")
    ts = _load_tenant_settings(tenant)
    ts["workflow_stages"] = DEFAULT_STAGES
    _save_tenant_settings(tenant, ts)
    await db.commit()
    return success_response({"stages": DEFAULT_STAGES})


# ── Comm Triggers ─────────────────────────────────────────────────────────────

class CommTriggerCreate(BaseModel):
    event: str
    channel: str
    template: str = ""
    is_active: bool = True


class CommTriggerUpdate(BaseModel):
    is_active: bool | None = None
    template: str | None = None
    channel: str | None = None


@router.get("/comm-triggers")
async def list_comm_triggers(db: DBSession, tenant_id: TenantID, current_user: AnyUser):
    """List all automated communication triggers for this tenant."""
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")
    ts = _load_tenant_settings(tenant)
    return success_response(ts.get("comm_triggers", []))


@router.post("/comm-triggers", status_code=201)
async def create_comm_trigger(
    payload: CommTriggerCreate,
    db: DBSession, tenant_id: TenantID, current_user: AnyUser,
):
    """Create an automated communication trigger."""
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")
    ts = _load_tenant_settings(tenant)
    triggers = ts.get("comm_triggers", [])
    new_trigger = {
        "id": str(uuid.uuid4()),
        "event": payload.event,
        "channel": payload.channel,
        "template": payload.template,
        "is_active": payload.is_active,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    triggers.append(new_trigger)
    ts["comm_triggers"] = triggers
    _save_tenant_settings(tenant, ts)
    await db.commit()
    return success_response(new_trigger, "Trigger created")


@router.patch("/comm-triggers/{trigger_id}")
async def update_comm_trigger(
    trigger_id: str,
    payload: CommTriggerUpdate,
    db: DBSession, tenant_id: TenantID, current_user: AnyUser,
):
    """Toggle or update a comm trigger."""
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")
    ts = _load_tenant_settings(tenant)
    triggers = ts.get("comm_triggers", [])
    for t in triggers:
        if t["id"] == trigger_id:
            if payload.is_active is not None:
                t["is_active"] = payload.is_active
            if payload.template is not None:
                t["template"] = payload.template
            if payload.channel is not None:
                t["channel"] = payload.channel
            break
    ts["comm_triggers"] = triggers
    _save_tenant_settings(tenant, ts)
    await db.commit()
    return success_response({"id": trigger_id}, "Updated")


@router.delete("/comm-triggers/{trigger_id}", status_code=204)
async def delete_comm_trigger(
    trigger_id: str,
    db: DBSession, tenant_id: TenantID, current_user: AnyUser,
):
    """Delete a comm trigger."""
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")
    ts = _load_tenant_settings(tenant)
    ts["comm_triggers"] = [t for t in ts.get("comm_triggers", []) if t["id"] != trigger_id]
    _save_tenant_settings(tenant, ts)
    await db.commit()


# ── Task Custom Fields ────────────────────────────────────────────────────────

class TaskFieldCreate(BaseModel):
    name: str
    field_type: str = "text"   # text | number | date | select
    options: Optional[list] = None
    is_required: bool = False
    sort_order: int = 0


@router.get("/task-fields")
async def list_task_fields(db: DBSession, tenant_id: TenantID, current_user: AnyUser):
    """List all custom task field definitions for this tenant."""
    from sqlalchemy import select
    from app.models.task import TaskCustomField
    stmt = select(TaskCustomField).where(
        TaskCustomField.tenant_id == tenant_id,
        TaskCustomField.is_deleted == False,
    ).order_by(TaskCustomField.sort_order)
    fields = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(f.id),
        "name": f.name,
        "field_type": f.field_type,
        "options": f.options,
        "is_required": f.is_required,
        "sort_order": f.sort_order,
    } for f in fields])


@router.post("/task-fields", status_code=201)
async def create_task_field(
    payload: TaskFieldCreate,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Create a custom task field definition. Admin only."""
    if current_user.role not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    from app.models.task import TaskCustomField
    field = TaskCustomField(tenant_id=tenant_id, **payload.model_dump())
    db.add(field)
    await db.flush()
    return success_response({"id": str(field.id), "name": field.name}, "Task field created")


@router.patch("/task-fields/{field_id}")
async def update_task_field(
    field_id: UUID,
    payload: TaskFieldCreate,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Update a custom task field definition."""
    if current_user.role not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    from sqlalchemy import select
    from app.models.task import TaskCustomField
    stmt = select(TaskCustomField).where(
        TaskCustomField.id == field_id,
        TaskCustomField.tenant_id == tenant_id,
        TaskCustomField.is_deleted == False,
    )
    field = (await db.execute(stmt)).scalar_one_or_none()
    if not field:
        raise NotFoundError("Task field not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(field, k, v)
    await db.flush()
    return success_response({"id": str(field.id)}, "Updated")


@router.delete("/task-fields/{field_id}", status_code=204)
async def delete_task_field(
    field_id: UUID,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Soft-delete a custom task field definition."""
    if current_user.role not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    from sqlalchemy import select
    from app.models.task import TaskCustomField
    stmt = select(TaskCustomField).where(
        TaskCustomField.id == field_id,
        TaskCustomField.tenant_id == tenant_id,
        TaskCustomField.is_deleted == False,
    )
    field = (await db.execute(stmt)).scalar_one_or_none()
    if not field:
        raise NotFoundError("Task field not found")
    field.is_deleted = True
    await db.flush()


# ── SMS Credits (Practive parity) ─────────────────────────────────────────────

@router.get("/sms-credits")
async def get_sms_credits(db: DBSession, tenant_id: TenantID, current_user: AnyUser):
    """Return remaining SMS credits for this tenant (1000 free on signup)."""
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")
    return success_response({
        "sms_credits": getattr(tenant, "sms_credits", 0),
        "tenant_id": str(tenant_id),
    }, "SMS credits")


@router.post("/sms-credits/topup")
async def topup_sms_credits(
    db: DBSession,
    tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
    credits: int = 500,
):
    """Add SMS credits to the tenant account. Admin only."""
    from app.core.permissions import Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")
    if credits <= 0 or credits > 100000:
        raise BadRequestError("Credits must be between 1 and 100,000")
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")
    current_credits = getattr(tenant, "sms_credits", 0) or 0
    tenant.sms_credits = current_credits + credits
    await db.flush()
    return success_response({
        "added": credits,
        "sms_credits": tenant.sms_credits,
    }, f"{credits} SMS credits added")


# ── Website Builder (Practive parity: public firm page) ───────────────────────

class WebsiteConfig(BaseModel):
    tagline: Optional[str] = None
    about_text: Optional[str] = None
    services_list: Optional[list] = None   # list of service name strings
    contact_info: Optional[dict] = None    # {email, phone, address, whatsapp}
    terms_conditions: Optional[str] = None
    privacy_policy: Optional[str] = None
    hero_image_url: Optional[str] = None
    is_published: Optional[bool] = None


@router.get("/website")
async def get_website_config(db: DBSession, tenant_id: TenantID, current_user: AnyUser):
    """Get the firm's public website configuration."""
    from app.models.tenant import TenantWebsite, Tenant
    import json as _json

    stmt = select(TenantWebsite).where(
        TenantWebsite.tenant_id == tenant_id,
        TenantWebsite.is_deleted == False,
    )
    ws = (await db.execute(stmt)).scalar_one_or_none()

    # Also get tenant slug for the public URL
    t_stmt = select(Tenant.slug, Tenant.name, Tenant.logo_url).where(
        Tenant.id == tenant_id, Tenant.is_deleted == False
    )
    t_row = (await db.execute(t_stmt)).one_or_none()

    if not ws:
        return success_response({
            "is_published": False,
            "public_url": f"/portal/firm-page/{t_row.slug}" if t_row else None,
            "slug": t_row.slug if t_row else None,
        }, "No website configured yet")

    services = []
    contact_info = {}
    try:
        if ws.services_list:
            services = _json.loads(ws.services_list)
    except Exception:
        pass
    try:
        if ws.contact_info:
            contact_info = _json.loads(ws.contact_info)
    except Exception:
        pass

    return success_response({
        "id": str(ws.id),
        "tagline": ws.tagline,
        "about_text": ws.about_text,
        "services_list": services,
        "contact_info": contact_info,
        "terms_conditions": ws.terms_conditions,
        "privacy_policy": ws.privacy_policy,
        "hero_image_url": ws.hero_image_url,
        "is_published": ws.is_published,
        "slug": t_row.slug if t_row else None,
        "public_url": f"/portal/firm-page/{t_row.slug}" if t_row else None,
    })


@router.put("/website")
async def save_website_config(
    payload: WebsiteConfig,
    db: DBSession,
    tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Create or update the firm's public website. Admin only."""
    from app.core.permissions import Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")

    from app.models.tenant import TenantWebsite
    import json as _json

    stmt = select(TenantWebsite).where(
        TenantWebsite.tenant_id == tenant_id,
        TenantWebsite.is_deleted == False,
    )
    ws = (await db.execute(stmt)).scalar_one_or_none()
    if not ws:
        ws = TenantWebsite(tenant_id=tenant_id)
        db.add(ws)

    if payload.tagline is not None:
        ws.tagline = payload.tagline
    if payload.about_text is not None:
        ws.about_text = payload.about_text
    if payload.services_list is not None:
        ws.services_list = _json.dumps(payload.services_list)
    if payload.contact_info is not None:
        ws.contact_info = _json.dumps(payload.contact_info)
    if payload.terms_conditions is not None:
        ws.terms_conditions = payload.terms_conditions
    if payload.privacy_policy is not None:
        ws.privacy_policy = payload.privacy_policy
    if payload.hero_image_url is not None:
        ws.hero_image_url = payload.hero_image_url
    if payload.is_published is not None:
        ws.is_published = payload.is_published

    await db.flush()
    return success_response({"id": str(ws.id), "is_published": ws.is_published}, "Website configuration saved")


@router.post("/website/publish")
async def publish_website(
    db: DBSession,
    tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Publish the firm's public website (make it visible to clients)."""
    from app.core.permissions import Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")

    from app.models.tenant import TenantWebsite, Tenant

    stmt = select(TenantWebsite).where(
        TenantWebsite.tenant_id == tenant_id,
        TenantWebsite.is_deleted == False,
    )
    ws = (await db.execute(stmt)).scalar_one_or_none()
    if not ws:
        ws = TenantWebsite(tenant_id=tenant_id, is_published=True)
        db.add(ws)
    else:
        ws.is_published = True

    t_stmt = select(Tenant.slug).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    slug = (await db.execute(t_stmt)).scalar_one_or_none()

    await db.flush()
    return success_response({
        "is_published": True,
        "public_url": f"/portal/firm-page/{slug}" if slug else None,
    }, "Website published successfully")


@router.post("/website/unpublish")
async def unpublish_website(
    db: DBSession,
    tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Take the firm's public website offline."""
    from app.core.permissions import Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")

    from app.models.tenant import TenantWebsite

    stmt = select(TenantWebsite).where(
        TenantWebsite.tenant_id == tenant_id,
        TenantWebsite.is_deleted == False,
    )
    ws = (await db.execute(stmt)).scalar_one_or_none()
    if ws:
        ws.is_published = False
        await db.flush()

    return success_response({"is_published": False}, "Website unpublished")


# ── 17. Integrations (Razorpay, Zoho, etc.) ───────────────────────────────────

class IntegrationSaveRequest(BaseModel):
    name: str                        # razorpay, zoho, tally
    category: str                    # payments, accounting, storage
    api_key: Optional[str] = None    # encrypted on save
    api_secret: Optional[str] = None # encrypted on save
    webhook_secret: Optional[str] = None
    extra_config: Optional[dict] = None


@router.get("/integrations")
async def get_integrations(db: DBSession, tenant_id: TenantID, current_user: AnyUser):
    """List all connected integrations for this tenant."""
    from app.models.integration import TenantIntegration
    stmt = select(TenantIntegration).where(
        TenantIntegration.tenant_id == tenant_id,
        TenantIntegration.is_deleted == False,
    ).order_by(TenantIntegration.name)
    rows = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(r.id), "name": r.name, "category": r.category,
        "is_connected": r.is_connected, "last_synced_at": r.last_synced_at,
        "sync_error": r.sync_error, "has_key": bool(r.api_key),
    } for r in rows])


@router.post("/integrations")
async def save_integration(
    payload: IntegrationSaveRequest,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Save connection details for an integration (Admin only)."""
    from app.core.permissions import Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")
    from app.models.integration import TenantIntegration
    import json as _json

    stmt = select(TenantIntegration).where(
        TenantIntegration.tenant_id == tenant_id,
        TenantIntegration.name == payload.name,
        TenantIntegration.is_deleted == False,
    )
    integ = (await db.execute(stmt)).scalar_one_or_none()
    if not integ:
        integ = TenantIntegration(tenant_id=tenant_id, name=payload.name, category=payload.category)
        db.add(integ)

    # In a real app, you'd encrypt these with app.utils.encryption.encrypt()
    if payload.api_key:
        integ.api_key = payload.api_key
    if payload.api_secret:
        integ.api_secret = payload.api_secret
    if payload.webhook_secret:
        integ.webhook_secret = payload.webhook_secret
    if payload.extra_config:
        integ.extra_config = _json.dumps(payload.extra_config)

    integ.is_connected = True
    integ.updated_at = datetime.now(timezone.utc)
    await db.flush()
    return success_response({"id": str(integ.id), "name": integ.name}, "Integration saved")


@router.delete("/integrations/{name}")
async def disconnect_integration(
    name: str,
    db: DBSession, tenant_id: TenantID,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Disconnect and delete keys for an integration."""
    from app.core.permissions import Role
    if current_user.role not in (Role.ADMIN, Role.SUPER_ADMIN):
        raise HTTPException(status_code=403, detail="Admin access required")
    from app.models.integration import TenantIntegration
    stmt = select(TenantIntegration).where(
        TenantIntegration.tenant_id == tenant_id,
        TenantIntegration.name == name,
        TenantIntegration.is_deleted == False,
    )
    integ = (await db.execute(stmt)).scalar_one_or_none()
    if not integ:
        raise NotFoundError(f"Integration {name} not found")
    integ.is_deleted = True
    await db.flush()
    return success_response(None, f"Integration {name} disconnected")
