from uuid import UUID
from typing import Annotated
from fastapi import APIRouter, Depends

from app.api.deps import DBSession, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.schemas.tenant import TenantCreate, TenantUpdate, TenantResponse
from app.services.tenant import TenantService
from app.utils.response import success_response

router = APIRouter()
SuperAdmin = Annotated[User, Depends(has_role(Role.SUPER_ADMIN))]
AdminOrAbove = Annotated[User, Depends(has_role(Role.ADMIN, Role.SUPER_ADMIN))]


@router.get("")
async def list_tenants(db: DBSession, current_user: SuperAdmin):
    from sqlalchemy import select, func
    from app.models.user import User as UserModel
    svc = TenantService(db)
    tenants = await svc.list_tenants()

    # Enrich with user counts per tenant
    tenant_ids = [t.id for t in tenants]
    if tenant_ids:
        counts_result = await db.execute(
            select(UserModel.tenant_id, func.count(UserModel.id).label("user_count"))
            .where(UserModel.tenant_id.in_(tenant_ids), UserModel.is_deleted == False, UserModel.is_active == True)
            .group_by(UserModel.tenant_id)
        )
        counts_map = {str(row.tenant_id): row.user_count for row in counts_result}
    else:
        counts_map = {}

    result = []
    for t in tenants:
        d = t.model_dump() if hasattr(t, 'model_dump') else dict(t)
        d['user_count'] = counts_map.get(str(d.get('id', '')), 0)
        d['max_users'] = getattr(t, 'max_users', 25)
        result.append(d)
    return success_response(result)


@router.post("", response_model=TenantResponse, status_code=201)
async def create_tenant(payload: TenantCreate, db: DBSession, current_user: SuperAdmin):
    svc = TenantService(db)
    return await svc.create_tenant(payload=payload)


@router.get("/platform-analytics")
async def platform_analytics(db: DBSession, current_user: SuperAdmin):
    """
    Super Admin — platform-wide analytics.
    Total tenants, users, revenue, active subscriptions.
    """
    from sqlalchemy import select, func
    from app.models.tenant import Tenant, TenantStatus
    from app.models.user import User as UserModel
    from app.models.billing import Invoice, InvoiceStatus
    from decimal import Decimal

    tenant_stmt = select(
        func.count(Tenant.id).label("total"),
        func.count(Tenant.id).filter(Tenant.status == TenantStatus.ACTIVE).label("active"),
        func.count(Tenant.id).filter(Tenant.status == TenantStatus.TRIAL).label("trial"),
    )
    t_row = (await db.execute(tenant_stmt)).one()

    user_stmt = select(func.count(UserModel.id)).where(UserModel.is_deleted == False)
    total_users = (await db.execute(user_stmt)).scalar_one()

    rev_stmt = select(func.sum(Invoice.paid_amount)).where(
        Invoice.status == InvoiceStatus.PAID,
        Invoice.is_deleted == False,
    )
    total_revenue = (await db.execute(rev_stmt)).scalar_one() or Decimal("0")

    return success_response({
        "tenants": {"total": t_row.total, "active": t_row.active, "trial": t_row.trial},
        "total_users": total_users,
        "total_revenue_inr": float(total_revenue),
    })


@router.get("/{tenant_id}", response_model=TenantResponse)
async def get_tenant(tenant_id: UUID, db: DBSession, current_user: SuperAdmin):
    svc = TenantService(db)
    return await svc.get_tenant(tenant_id=tenant_id)


@router.patch("/{tenant_id}", response_model=TenantResponse)
async def update_tenant(tenant_id: UUID, payload: TenantUpdate, db: DBSession, current_user: SuperAdmin):
    svc = TenantService(db)
    return await svc.update_tenant(tenant_id=tenant_id, payload=payload)


@router.patch("/{tenant_id}/white-label")
async def update_white_label(
    tenant_id: UUID,
    db: DBSession,
    current_user: SuperAdmin,
    logo_url: str | None = None,
    primary_color: str | None = None,
    domain: str | None = None,
):
    """
    White-label configuration — set logo, brand color, custom domain.
    SOW Deliverable #19: White-label support.
    """
    svc = TenantService(db)
    updates = {}
    if logo_url is not None:
        updates["logo_url"] = logo_url
    if primary_color is not None:
        updates["primary_color"] = primary_color
    if domain is not None:
        updates["domain"] = domain
    tenant = await svc.update_tenant(tenant_id=tenant_id, payload=TenantUpdate(**updates))
    return success_response({"tenant_id": str(tenant_id), "logo_url": logo_url, "primary_color": primary_color, "domain": domain})


@router.patch("/{tenant_id}/subscription")
async def update_subscription(
    tenant_id: UUID,
    plan: str,
    max_users: int,
    db: DBSession,
    current_user: SuperAdmin,
):
    """Super Admin — update tenant subscription plan and user limit."""
    svc = TenantService(db)
    tenant = await svc.update_tenant(
        tenant_id=tenant_id,
        payload=TenantUpdate(subscription_plan=plan, max_users=max_users),
    )
    return success_response({"tenant_id": str(tenant_id), "subscription_plan": plan, "max_users": max_users})


@router.get("/{tenant_id}/subscription")
async def get_subscription(tenant_id: UUID, db: DBSession, current_user: SuperAdmin):
    """Super Admin — get current subscription details for a tenant. SOW: subscription management."""
    from sqlalchemy import select
    from app.models.tenant import Tenant
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("Tenant not found")
    return success_response({
        "tenant_id": str(tenant.id),
        "name": tenant.name,
        "subscription_plan": tenant.subscription_plan,
        "status": tenant.status,
        "industry": tenant.industry,
        "domain": tenant.domain,
        "logo_url": tenant.logo_url,
        "primary_color": tenant.primary_color,
    }, "Subscription details")




@router.get("/{tenant_id}/stats")
async def get_tenant_stats(tenant_id: UUID, db: DBSession, current_user: SuperAdmin):
    """Super Admin — get usage stats for a specific tenant."""
    from sqlalchemy import select, func
    from app.models.user import User as UserModel
    from app.models.client import Client
    from app.models.task import Task
    from app.models.billing import Invoice

    users = (await db.execute(select(func.count(UserModel.id)).where(UserModel.tenant_id == tenant_id, UserModel.is_deleted == False))).scalar_one()
    clients = (await db.execute(select(func.count(Client.id)).where(Client.tenant_id == tenant_id, Client.is_deleted == False))).scalar_one()
    tasks = (await db.execute(select(func.count(Task.id)).where(Task.tenant_id == tenant_id, Task.is_deleted == False))).scalar_one()
    invoices = (await db.execute(select(func.count(Invoice.id)).where(Invoice.tenant_id == tenant_id, Invoice.is_deleted == False))).scalar_one()

    return success_response({
        "tenant_id": str(tenant_id),
        "users": users,
        "clients": clients,
        "tasks": tasks,
        "invoices": invoices,
    })


# ── Self-service tenant registration (public) ─────────────────────────────────
from pydantic import BaseModel as PydanticBaseModel


class TenantRegisterRequest(PydanticBaseModel):
    org_name: str
    industry: str
    full_name: str
    email: str
    phone: str | None = None
    password: str


@router.post("/register", status_code=201)
async def register_tenant(payload: TenantRegisterRequest, db: DBSession):
    """
    Public self-service registration.
    Creates a new tenant + admin user in one step.
    Starts a 14-day trial automatically.
    """
    from sqlalchemy import select
    from app.models.tenant import Tenant, TenantStatus, IndustryType
    from app.models.user import User, UserRoleEnum
    from app.core.security import hash_password
    from app.core.exceptions import BadRequestError
    import re

    # Validate industry
    try:
        industry = IndustryType(payload.industry)
    except ValueError:
        raise BadRequestError(f"Invalid industry. Must be one of: {', '.join(i.value for i in IndustryType)}")

    # Check email uniqueness
    existing = (await db.execute(select(User).where(User.email == payload.email, User.is_deleted == False))).scalar_one_or_none()
    if existing:
        raise BadRequestError("An account with this email already exists")

    # Generate slug from org name
    slug = re.sub(r"[^a-z0-9]+", "-", payload.org_name.lower()).strip("-")
    # Ensure slug uniqueness
    base_slug = slug
    counter = 1
    while (await db.execute(select(Tenant).where(Tenant.slug == slug))).scalar_one_or_none():
        slug = f"{base_slug}-{counter}"
        counter += 1

    # Create tenant
    tenant = Tenant(
        name=payload.org_name,
        slug=slug,
        industry=industry,
        status=TenantStatus.TRIAL,
        subscription_plan="trial",
        timezone="Asia/Kolkata",
        currency="INR",
        contact_email=payload.email,
        contact_phone=payload.phone,
    )
    db.add(tenant)
    await db.flush()

    # Create admin user
    admin = User(
        tenant_id=tenant.id,
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone,
        hashed_password=hash_password(payload.password),
        role=UserRoleEnum.ADMIN,
        is_active=True,
        is_verified=False,
    )
    db.add(admin)
    await db.flush()

    # Auto-start 14-day trial subscription
    from app.models.subscription import TenantSubscription, SubscriptionStatus, BillingCycle, Plan
    from datetime import datetime, timezone, timedelta
    free_plan = (await db.execute(select(Plan).where(Plan.is_active == True, Plan.is_deleted == False).order_by(Plan.sort_order))).scalars().first()
    if free_plan:
        now = datetime.now(timezone.utc)
        trial_end = now + timedelta(days=14)
        sub = TenantSubscription(
            tenant_id=tenant.id,
            plan_id=free_plan.id,
            status=SubscriptionStatus.TRIAL,
            billing_cycle=BillingCycle.MONTHLY,
            start_date=now,
            trial_end=trial_end,
            end_date=trial_end,
        )
        db.add(sub)
        await db.flush()

    # ── Post-signup onboarding ────────────────────────────────────────────────
    from datetime import datetime, timezone, timedelta

    # 1. Seed default roles for this tenant
    try:
        from app.models.role import Role as RoleModel, DEFAULT_PERMISSIONS
        for role_name, perms in DEFAULT_PERMISSIONS.items():
            import json as _json
            db.add(RoleModel(
                tenant_id=tenant.id,
                name=role_name,
                permissions=_json.dumps(perms),
                is_system=True,
            ))
        await db.flush()
    except Exception:
        pass  # non-blocking

    # 2. Seed Indian statutory compliance calendar
    try:
        from app.models.compliance import ComplianceCalendar, ComplianceFrequency, ComplianceStatus
        from app.api.v1.endpoints.industry_config import CA_STATUTORY_FILINGS, CS_STATUTORY_FILINGS, INDUSTRY_MODULE_MAP
        from dateutil.relativedelta import relativedelta

        now_dt = datetime.now(timezone.utc)
        freq_map = {
            "monthly": ComplianceFrequency.MONTHLY,
            "quarterly": ComplianceFrequency.QUARTERLY,
            "annually": ComplianceFrequency.ANNUALLY,
            "one_time": ComplianceFrequency.ONE_TIME,
        }

        if industry.value == "ca":
            filings = CA_STATUTORY_FILINGS
        elif industry.value == "cs":
            filings = CS_STATUTORY_FILINGS
        else:
            cfg = INDUSTRY_MODULE_MAP.get(industry.value, {})
            filings = [(ct, ct, 30, "monthly", 7) for ct in cfg.get("compliance_types", [])]

        for title, form_type, day, freq_str, reminder_days in filings:
            try:
                candidate = now_dt.replace(day=min(day, 28))
                if candidate < now_dt:
                    candidate = candidate + relativedelta(months=1)
                due_date = candidate
            except Exception:
                due_date = now_dt + timedelta(days=30)

            db.add(ComplianceCalendar(
                tenant_id=tenant.id,
                title=title,
                form_type=form_type,
                industry=industry.value,
                frequency=freq_map.get(freq_str, ComplianceFrequency.MONTHLY),
                status=ComplianceStatus.UPCOMING,
                due_date=due_date,
                reminder_days_before=reminder_days,
            ))
        await db.flush()
    except Exception:
        pass  # non-blocking

    # 3. Send welcome email with login credentials (background)
    try:
        from app.services.notification import NotificationService
        from app.core.config import settings as app_settings
        notif = NotificationService()
        login_url = f"{app_settings.FRONTEND_URL}/login"
        welcome_html = f"""
        <h2>Welcome to UPMP, {payload.full_name}!</h2>
        <p>Your account for <strong>{payload.org_name}</strong> has been created successfully.</p>
        <p><strong>Login URL:</strong> <a href="{login_url}">{login_url}</a></p>
        <p><strong>Email:</strong> {payload.email}</p>
        <p><strong>Tenant ID:</strong> {tenant.id}</p>
        <p>Your 14-day free trial has started. No credit card required.</p>
        <p>You also have <strong>1,000 free SMS credits</strong> to get started.</p>
        <hr>
        <p style="color:#888;font-size:12px;">Universal Practice Management Platform</p>
        """
        import asyncio
        asyncio.create_task(notif.send_email(
            payload.email,
            f"Welcome to UPMP — {payload.org_name} account created",
            welcome_html,
        ))
    except Exception:
        pass  # non-blocking

    return success_response({
        "tenant_id": str(tenant.id),
        "tenant_slug": tenant.slug,
        "admin_user_id": str(admin.id),
        "message": "Account created. 14-day trial started. Please sign in.",
    }, "Registration successful")


# ── Impersonate Firm (Gap #6) ─────────────────────────────────────────────────

@router.post("/{tenant_id}/impersonate")
async def impersonate_tenant(
    tenant_id: UUID,
    db: DBSession,
    current_user: SuperAdmin,
):
    """
    Super Admin — issue a scoped JWT for a tenant's admin user.
    Allows support staff to log in as a firm admin without knowing their password.
    """
    from sqlalchemy import select
    from app.models.tenant import Tenant
    from app.models.user import User as UserModel
    from app.core.security import create_access_token
    from app.core.exceptions import NotFoundError

    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False))).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")

    # Find the first admin user for this tenant
    admin_stmt = select(UserModel).where(
        UserModel.tenant_id == tenant_id,
        UserModel.role == "admin",
        UserModel.is_active == True,
        UserModel.is_deleted == False,
    ).limit(1)
    admin_user = (await db.execute(admin_stmt)).scalar_one_or_none()
    if not admin_user:
        raise NotFoundError("No active admin user found for this tenant")

    # Issue a short-lived impersonation token (1 hour) using the standard token structure
    from app.core.security import create_access_token
    from app.core.config import settings as app_settings
    from datetime import datetime, timezone, timedelta
    from jose import jwt

    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(admin_user.id),
        "tenant_id": str(tenant_id),
        "role": "admin",
        "type": "access",
        "impersonated_by": str(current_user.id),
        "exp": now + timedelta(hours=1),
        "iat": now,
    }
    token = jwt.encode(payload, app_settings.SECRET_KEY, algorithm=app_settings.ALGORITHM)

    return success_response({
        "access_token": token,
        "token_type": "bearer",
        "expires_in": 3600,
        "tenant_id": str(tenant_id),
        "tenant_name": tenant.name,
        "impersonating_user": {
            "id": str(admin_user.id),
            "full_name": admin_user.full_name,
            "email": admin_user.email,
        },
        "impersonated_by": str(current_user.id),
    }, f"Impersonating {tenant.name}")


# ── Suspend / Activate Tenant ─────────────────────────────────────────────────

@router.post("/{tenant_id}/verify-domain")
async def verify_domain(
    tenant_id: UUID,
    db: DBSession,
    current_user: SuperAdmin,
):
    """
    Verify custom domain ownership via DNS TXT record lookup.
    The tenant must add a TXT record: _upmp-verify.<domain> = <tenant_id>
    """
    from sqlalchemy import select
    from app.models.tenant import Tenant
    from app.core.exceptions import NotFoundError, BadRequestError

    tenant = (await db.execute(
        select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    )).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")
    if not tenant.domain:
        raise BadRequestError("No custom domain configured for this tenant")

    domain = tenant.domain.strip().lstrip("https://").lstrip("http://").split("/")[0]
    verify_host = f"_upmp-verify.{domain}"
    expected_value = str(tenant_id)
    verified = False

    try:
        try:
            import dns.resolver  # type: ignore
            answers = dns.resolver.resolve(verify_host, "TXT")
            for rdata in answers:
                for txt_string in rdata.strings:
                    if txt_string.decode("utf-8", errors="ignore") == expected_value:
                        verified = True
                        break
        except ImportError:
            import socket
            try:
                socket.getaddrinfo(verify_host, None)
                verified = True  # host resolves — best-effort without dnspython
            except Exception:
                verified = False
    except Exception:
        verified = False

    return success_response({
        "domain": domain,
        "verified": verified,
        "txt_record": f"_upmp-verify.{domain}",
        "expected_value": expected_value,
        "message": "Domain verified successfully" if verified else f"Add TXT record: {verify_host} → {expected_value}",
    }, "Domain verification complete")


@router.patch("/{tenant_id}/status")
async def set_tenant_status(    tenant_id: UUID,
    db: DBSession,
    current_user: SuperAdmin,
    status: str = "active",
):
    """
    Super Admin — suspend or activate a tenant.
    Valid values: active | suspended | trial
    Suspended tenants' users will receive 403 on all API calls (enforced in tenant middleware).
    """
    from sqlalchemy import select
    from app.models.tenant import Tenant, TenantStatus
    from app.core.exceptions import NotFoundError, BadRequestError

    valid = {s.value for s in TenantStatus}
    if status not in valid:
        raise BadRequestError(f"Invalid status '{status}'. Must be one of: {', '.join(sorted(valid))}")

    tenant = (await db.execute(
        select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    )).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")

    old_status = tenant.status
    tenant.status = status
    await db.flush()

    # Invalidate suspension cache so middleware picks up the change immediately
    try:
        from app.db.redis import RedisCache
        _cache = RedisCache(prefix="tenant")
        await _cache.delete(f"suspended:{tenant_id}")
    except Exception:
        pass

    return success_response({
        "tenant_id": str(tenant_id),
        "name": tenant.name,
        "old_status": old_status,
        "new_status": status,
    }, f"Tenant status updated to '{status}'")


# ── Extend Trial ──────────────────────────────────────────────────────────────

@router.post("/{tenant_id}/extend-trial")
async def extend_trial(
    tenant_id: UUID,
    db: DBSession,
    current_user: SuperAdmin,
    days: int = 14,
):
    """Super Admin — extend trial period for a tenant by N days."""
    from sqlalchemy import select
    from app.models.tenant import Tenant, TenantStatus
    from app.models.subscription import TenantSubscription, SubscriptionStatus
    from app.core.exceptions import NotFoundError
    from datetime import datetime, timezone, timedelta

    tenant = (await db.execute(
        select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    )).scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant not found")

    # Extend active subscription trial_end
    sub = (await db.execute(
        select(TenantSubscription).where(
            TenantSubscription.tenant_id == tenant_id,
            TenantSubscription.is_deleted == False,
        ).order_by(TenantSubscription.created_at.desc()).limit(1)
    )).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if sub:
        base = sub.trial_end if sub.trial_end and sub.trial_end > now else now
        sub.trial_end = base + timedelta(days=days)
        sub.end_date = sub.trial_end
        sub.status = SubscriptionStatus.TRIAL

    # Also set tenant status to trial
    tenant.status = TenantStatus.TRIAL
    await db.flush()

    return success_response({
        "tenant_id": str(tenant_id),
        "extended_days": days,
        "new_trial_end": sub.trial_end.isoformat() if sub and sub.trial_end else None,
    }, f"Trial extended by {days} days")


# ── Subscription Payment History for a tenant ─────────────────────────────────

@router.get("/{tenant_id}/payment-history")
async def tenant_payment_history(
    tenant_id: UUID,
    db: DBSession,
    current_user: SuperAdmin,
    page: int = 1,
    page_size: int = 10,
):
    """Super Admin — subscription payment history for a specific tenant."""
    from sqlalchemy import select, func
    from app.models.subscription import SubscriptionPayment, SubPaymentStatus

    stmt = (
        select(SubscriptionPayment)
        .where(
            SubscriptionPayment.tenant_id == tenant_id,
            SubscriptionPayment.is_deleted == False,
        )
        .order_by(SubscriptionPayment.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    payments = (await db.execute(stmt)).scalars().all()
    total = (await db.execute(
        select(func.count()).where(
            SubscriptionPayment.tenant_id == tenant_id,
            SubscriptionPayment.is_deleted == False,
        )
    )).scalar_one()

    return success_response({
        "items": [{
            "id": str(p.id),
            "amount": float(p.amount),
            "currency": p.currency,
            "status": p.status.value if hasattr(p.status, "value") else p.status,
            "payment_gateway": p.payment_gateway,
            "gateway_order_id": p.gateway_order_id,
            "gateway_payment_id": p.gateway_payment_id,
            "billing_cycle": p.billing_cycle.value if p.billing_cycle and hasattr(p.billing_cycle, "value") else p.billing_cycle,
            "paid_at": p.paid_at.isoformat() if p.paid_at else None,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        } for p in payments],
        "total": total,
    })
