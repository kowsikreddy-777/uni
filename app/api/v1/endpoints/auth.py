from datetime import datetime, timezone, timedelta
from typing import Any, Annotated
from fastapi import APIRouter, Depends, Request, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
import pyotp

from app.api.deps import DBSession, get_current_user
from app.core.security import (
    verify_password, create_access_token, create_refresh_token,
    decode_token, generate_otp_secret, generate_otp, verify_otp,
    create_password_reset_token,
)
from app.core.exceptions import UnauthorizedError, BadRequestError, NotFoundError
from app.core.config import settings
from app.repositories.user import UserRepository
from app.repositories.auth import RefreshTokenRepository
from app.schemas.auth import (
    LoginRequest, TokenResponse, RefreshRequest,
    OTPRequest, OTPVerifyRequest,
)
from app.services.notification import NotificationService

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, request: Request, db: DBSession):
    """Email + password login for Admin / Employee."""
    repo = UserRepository(db)
    user = await repo.get_by_email(payload.email, str(payload.tenant_id))

    if not user or not verify_password(payload.password, user.hashed_password or ""):
        raise UnauthorizedError("Invalid credentials")

    if not user.is_active:
        raise UnauthorizedError("Account is inactive")

    access_token = create_access_token(user.id, str(user.tenant_id), user.role)
    refresh_token = create_refresh_token(user.id, str(user.tenant_id))

    rt_repo = RefreshTokenRepository(db)
    await rt_repo.store(
        user_id=user.id,
        token=refresh_token,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        ip=request.client.host if request.client else None,
        device=request.headers.get("user-agent"),
        tenant_id=user.tenant_id,
    )

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        role=user.role,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(payload: RefreshRequest, db: DBSession):
    """Exchange a valid refresh token for a new access token."""
    decoded = decode_token(payload.refresh_token)
    if not decoded or decoded.get("type") != "refresh":
        raise UnauthorizedError("Invalid refresh token")

    rt_repo = RefreshTokenRepository(db)
    stored = await rt_repo.get_valid(payload.refresh_token)
    if not stored:
        raise UnauthorizedError("Refresh token revoked or expired")

    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(decoded["sub"], decoded["tenant_id"])
    if not user or not user.is_active:
        raise UnauthorizedError("User not found")

    # Rotate: revoke old, issue new
    await rt_repo.revoke(stored.id)
    new_access = create_access_token(user.id, str(user.tenant_id), user.role)
    new_refresh = create_refresh_token(user.id, str(user.tenant_id))

    await rt_repo.store(
        user_id=user.id,
        token=new_refresh,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        tenant_id=user.tenant_id,
    )

    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        token_type="bearer",
        role=user.role,
    )


@router.post("/otp/request")
async def request_otp(
    payload: OTPRequest,
    background_tasks: BackgroundTasks,
    db: DBSession,
):
    """OTP login — sends OTP via SMS (phone) or Email. Provide either phone or email."""
    from app.core.exceptions import BadRequestError

    if not payload.phone and not payload.email:
        raise BadRequestError("Provide either phone or email")

    repo = UserRepository(db)
    # Look up user by phone or email
    if payload.phone:
        user = await repo.get_by_phone(payload.phone, str(payload.tenant_id))
    else:
        user = await repo.get_by_email(payload.email, str(payload.tenant_id))

    if not user:
        return {"message": "If this contact is registered, an OTP has been sent"}

    if not user.otp_secret:
        user.otp_secret = generate_otp_secret()
        await db.flush()

    otp = generate_otp(user.otp_secret)
    notif = NotificationService()

    # Send via SMS if phone provided, else send via email
    if payload.phone:
        background_tasks.add_task(
            notif.send_sms, payload.phone,
            f"Your OTP is {otp}. Valid for {settings.OTP_EXPIRE_MINUTES} minutes."
        )
    else:
        background_tasks.add_task(
            notif.send_email, payload.email,
            "Your OTP Login Code",
            f"<p>Your one-time password is: <strong style='font-size:24px;letter-spacing:4px'>{otp}</strong></p>"
            f"<p>Valid for {settings.OTP_EXPIRE_MINUTES} minutes. Do not share this code.</p>",
        )

    # In development mode, always return OTP in response for easy testing
    if settings.ENVIRONMENT == "development":
        return {
            "message": "If this contact is registered, an OTP has been sent",
            "dev_otp": otp,
            "dev_note": "⚠️ OTP shown only in development mode. Not visible in production.",
        }

    return {"message": "If this contact is registered, an OTP has been sent"}


@router.post("/otp/verify", response_model=TokenResponse)
async def verify_otp_login(payload: OTPVerifyRequest, db: DBSession):
    """Verify OTP (sent via SMS or Email) and return tokens."""
    from app.core.exceptions import BadRequestError

    if not payload.phone and not payload.email:
        raise BadRequestError("Provide either phone or email")

    repo = UserRepository(db)
    # Look up same way as request
    if payload.phone:
        user = await repo.get_by_phone(payload.phone, str(payload.tenant_id))
    else:
        user = await repo.get_by_email(payload.email, str(payload.tenant_id))

    if not user or not user.otp_secret:
        raise UnauthorizedError("Invalid OTP")

    if not verify_otp(user.otp_secret, payload.otp):
        raise UnauthorizedError("Invalid or expired OTP")

    access_token = create_access_token(user.id, str(user.tenant_id), user.role)
    refresh_token = create_refresh_token(user.id, str(user.tenant_id))

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        role=user.role,
    )


@router.post("/logout")
async def logout(payload: RefreshRequest, db: DBSession):
    """Revoke refresh token on logout."""
    rt_repo = RefreshTokenRepository(db)
    await rt_repo.revoke_by_token(payload.refresh_token)
    return {"message": "Logged out successfully"}


# ── TOTP / 2FA ────────────────────────────────────────────────────────────────

@router.post("/2fa/setup")
async def setup_2fa(db: DBSession, current_user: Annotated[Any, Depends(get_current_user)]):
    """
    Generate a TOTP secret and provisioning URI for the authenticated user.
    User must call /2fa/enable with a valid OTP to activate 2FA.
    """
    from app.repositories.user import UserRepository as UR
    secret = generate_otp_secret()
    totp = pyotp.TOTP(secret)
    provisioning_uri = totp.provisioning_uri(
        name=current_user.email or str(current_user.id),
        issuer_name="UPMP",
    )
    # Store secret temporarily (not yet enabled)
    repo = UR(db)
    await repo.update(current_user.id, str(current_user.tenant_id), totp_secret=secret)
    return {"success": True, "message": "Scan QR with authenticator app", "data": {
        "secret": secret,
        "provisioning_uri": provisioning_uri,
    }}


@router.post("/2fa/enable")
async def enable_2fa(
    otp: str,
    db: DBSession,
    current_user: Annotated[Any, Depends(get_current_user)],
):
    """Verify OTP from authenticator app and enable 2FA for the account."""
    from app.repositories.user import UserRepository as UR
    if not current_user.totp_secret:
        raise BadRequestError("Run /2fa/setup first")
    if not verify_otp(current_user.totp_secret, otp):
        raise UnauthorizedError("Invalid OTP — check your authenticator app")
    repo = UR(db)
    await repo.update(current_user.id, str(current_user.tenant_id), totp_enabled=True)
    return {"success": True, "message": "2FA enabled successfully", "data": None}


@router.post("/2fa/disable")
async def disable_2fa(
    otp: str,
    db: DBSession,
    current_user: Annotated[Any, Depends(get_current_user)],
):
    """Disable 2FA — requires a valid OTP to confirm."""
    from app.repositories.user import UserRepository as UR
    if not current_user.totp_enabled:
        raise BadRequestError("2FA is not enabled")
    if not verify_otp(current_user.totp_secret, otp):
        raise UnauthorizedError("Invalid OTP")
    repo = UR(db)
    await repo.update(current_user.id, str(current_user.tenant_id), totp_enabled=False, totp_secret=None)
    return {"success": True, "message": "2FA disabled", "data": None}


# ── Forgot / Reset Password ───────────────────────────────────────────────────

class ForgotPasswordRequest(BaseModel):
    email: str
    tenant_id: str


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str
    confirm_password: str


@router.post("/forgot-password")
async def forgot_password(
    payload: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: DBSession,
):
    """
    Request a password reset link.
    Always returns 200 to prevent email enumeration.
    """
    from app.repositories.user import UserRepository as UR
    from app.repositories.auth import PasswordResetTokenRepository
    from app.core.security import create_password_reset_token
    from app.services.notification import NotificationService
    from datetime import timedelta

    repo = UR(db)
    user = await repo.get_by_email(payload.email, payload.tenant_id)

    if user and user.is_active:
        reset_token = create_password_reset_token(user.id, str(user.tenant_id))
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
        prt_repo = PasswordResetTokenRepository(db)
        await prt_repo.store(user.id, reset_token, expires_at)

        reset_url = f"{settings.FRONTEND_URL}/reset-password?token={reset_token}"
        notif = NotificationService()
        background_tasks.add_task(
            notif.send_email,
            payload.email,
            "Password Reset Request",
            f"""<p>Hi {user.full_name},</p>
            <p>You requested a password reset. Click the link below to reset your password:</p>
            <p><a href="{reset_url}">{reset_url}</a></p>
            <p>This link expires in 15 minutes.</p>
            <p>If you did not request this, please ignore this email.</p>""",
        )

    return {"success": True, "message": "If this email is registered, a reset link has been sent.", "data": None}


@router.post("/reset-password")
async def reset_password(payload: ResetPasswordRequest, db: DBSession):
    """Reset password using the token from the forgot-password email."""
    from app.repositories.user import UserRepository as UR
    from app.repositories.auth import PasswordResetTokenRepository
    from app.core.security import decode_token, hash_password

    if payload.new_password != payload.confirm_password:
        raise BadRequestError("Passwords do not match")

    if len(payload.new_password) < 8:
        raise BadRequestError("Password must be at least 8 characters")

    decoded = decode_token(payload.token)
    if not decoded or decoded.get("type") != "password_reset":
        raise UnauthorizedError("Invalid or expired reset token")

    user_id = decoded.get("sub")
    tenant_id = decoded.get("tenant_id")

    prt_repo = PasswordResetTokenRepository(db)
    prt = await prt_repo.get_valid(payload.token)
    if not prt:
        raise UnauthorizedError("Reset token already used or invalid")

    repo = UR(db)
    user = await repo.get_by_id(user_id, tenant_id)
    if not user or not user.is_active:
        raise UnauthorizedError("Invalid reset token")

    await repo.update(user_id, tenant_id, hashed_password=hash_password(payload.new_password))
    await prt_repo.consume(prt.id)

    return {"success": True, "message": "Password reset successfully. Please log in.", "data": None}
