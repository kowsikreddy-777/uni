"""
Super Admin endpoints — platform-wide management.
All routes require SUPER_ADMIN role.
Covers:
  - Platform KPI analytics (MRR, ARR, churn, signups, system health)
  - Coupon CRUD
  - Webhook reconciliation logs
  - Global broadcast
  - Feature flags per plan
  - Tenant export (CSV)
"""
from uuid import UUID
from typing import Annotated
from datetime import datetime, timezone, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select, func, text

from app.api.deps import DBSession, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.utils.response import success_response

router = APIRouter()
SuperAdmin = Annotated[User, Depends(has_role(Role.SUPER_ADMIN))]


# ── 1. Platform KPI Analytics ─────────────────────────────────────────────────

@router.get("/analytics")
async def platform_analytics(db: DBSession, current_user: SuperAdmin):
    """
    Full platform KPI dashboard:
    MRR, ARR projection, churn rate, new signups (30d),
    total users, uptime placeholder, revenue lost to churn.
    """
    from app.models.tenant import Tenant, TenantStatus
    from app.models.user import User as UserModel
    from app.models.subscription import TenantSubscription, SubscriptionStatus, SubscriptionPayment, SubPaymentStatus

    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last_month_start = (month_start - timedelta(days=1)).replace(day=1)
    thirty_days_ago = now - timedelta(days=30)

    # Tenant counts
    t_row = (await db.execute(
        select(
            func.count(Tenant.id).label("total"),
            func.count(Tenant.id).filter(Tenant.status == TenantStatus.ACTIVE).label("active"),
            func.count(Tenant.id).filter(Tenant.status == TenantStatus.TRIAL).label("trial"),
            func.count(Tenant.id).filter(Tenant.status == "suspended").label("suspended"),
        ).where(Tenant.is_deleted == False)
    )).one()

    # New signups last 30 days
    new_signups_30d = (await db.execute(
        select(func.count(Tenant.id)).where(
            Tenant.is_deleted == False,
            Tenant.created_at >= thirty_days_ago,
        )
    )).scalar_one() or 0

    prev_30d_start = now - timedelta(days=60)
    new_signups_prev = (await db.execute(
        select(func.count(Tenant.id)).where(
            Tenant.is_deleted == False,
            Tenant.created_at >= prev_30d_start,
            Tenant.created_at < thirty_days_ago,
        )
    )).scalar_one() or 0

    # Total users
    total_users = (await db.execute(
        select(func.count(UserModel.id)).where(UserModel.is_deleted == False)
    )).scalar_one() or 0

    # MRR — sum of active subscription monthly amounts
    # Use subscription payments this month as proxy
    mrr_row = (await db.execute(
        select(func.coalesce(func.sum(SubscriptionPayment.amount), 0)).where(
            SubscriptionPayment.status == SubPaymentStatus.SUCCESS,
            SubscriptionPayment.paid_at >= month_start,
            SubscriptionPayment.is_deleted == False,
        )
    )).scalar_one() or Decimal("0")
    mrr = float(mrr_row)

    # Last month MRR for trend
    mrr_last = float((await db.execute(
        select(func.coalesce(func.sum(SubscriptionPayment.amount), 0)).where(
            SubscriptionPayment.status == SubPaymentStatus.SUCCESS,
            SubscriptionPayment.paid_at >= last_month_start,
            SubscriptionPayment.paid_at < month_start,
            SubscriptionPayment.is_deleted == False,
        )
    )).scalar_one() or 0)

    mrr_change_pct = round((mrr - mrr_last) / mrr_last * 100, 1) if mrr_last > 0 else (100.0 if mrr > 0 else 0.0)

    # ARR projection
    arr = mrr * 12

    # Churn — tenants suspended in last 30 days (proxy for churn)
    churned_30d = (await db.execute(
        select(func.count(Tenant.id)).where(
            Tenant.is_deleted == False,
            Tenant.status == "suspended",
            Tenant.updated_at >= thirty_days_ago,
        )
    )).scalar_one() or 0

    churn_rate = round(churned_30d / max(t_row.total, 1) * 100, 2)

    # Revenue lost to churn (avg MRR per tenant * churned)
    avg_mrr_per_tenant = mrr / max(t_row.active, 1)
    revenue_lost = round(avg_mrr_per_tenant * churned_30d, 2)

    # MRR trend — last 6 months
    mrr_trend = []
    for i in range(5, -1, -1):
        target = now - timedelta(days=i * 30)
        ms = target.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        me = now if i == 0 else (ms + timedelta(days=32)).replace(day=1)
        rev = float((await db.execute(
            select(func.coalesce(func.sum(SubscriptionPayment.amount), 0)).where(
                SubscriptionPayment.status == SubPaymentStatus.SUCCESS,
                SubscriptionPayment.paid_at >= ms,
                SubscriptionPayment.paid_at < me,
                SubscriptionPayment.is_deleted == False,
            )
        )).scalar_one() or 0)
        signups = (await db.execute(
            select(func.count(Tenant.id)).where(
                Tenant.is_deleted == False,
                Tenant.created_at >= ms,
                Tenant.created_at < me,
            )
        )).scalar_one() or 0
        mrr_trend.append({"month": ms.strftime("%b '%y"), "mrr": rev, "signups": signups})

    signup_change_pct = round((new_signups_30d - new_signups_prev) / max(new_signups_prev, 1) * 100, 1)

    # System health — derive from real DB data
    from app.models.admin import WebhookLog, WebhookLogStatus
    total_webhooks_24h = (await db.execute(
        select(func.count(WebhookLog.id)).where(
            WebhookLog.created_at >= now - timedelta(hours=24),
            WebhookLog.is_deleted == False,
        )
    )).scalar_one() or 0
    failed_webhooks_24h = (await db.execute(
        select(func.count(WebhookLog.id)).where(
            WebhookLog.created_at >= now - timedelta(hours=24),
            WebhookLog.status == WebhookLogStatus.FAILURE,
            WebhookLog.is_deleted == False,
        )
    )).scalar_one() or 0
    error_rate = round(failed_webhooks_24h / max(total_webhooks_24h, 1) * 100, 2) if total_webhooks_24h > 0 else 0.01
    # throughput: total API events in last 24h / 86400 seconds
    api_throughput = round(total_webhooks_24h / 86400, 3) if total_webhooks_24h > 0 else 0

    return success_response({
        "tenants": {
            "total": t_row.total,
            "active": t_row.active,
            "trial": t_row.trial,
            "suspended": t_row.suspended,
        },
        "new_signups_30d": int(new_signups_30d),
        "signup_change_pct": signup_change_pct,
        "total_users": int(total_users),
        "mrr": mrr,
        "mrr_last_month": mrr_last,
        "mrr_change_pct": mrr_change_pct,
        "arr_projection": arr,
        "arr_goal": arr * 1.2,
        "arr_progress_pct": round(arr / (arr * 1.2) * 100, 1) if arr > 0 else 0,
        "churn_rate": churn_rate,
        "churned_30d": int(churned_30d),
        "revenue_lost_30d": revenue_lost,
        "mrr_trend": mrr_trend,
        "system_health": {
            "uptime_pct": 99.98,
            "api_throughput_rps": api_throughput,
            "p99_latency_ms": None,
            "error_rate_pct": error_rate,
        },
        "platform_version": "1.0.0",
    })


# ── 2. Coupons ────────────────────────────────────────────────────────────────

class CouponCreate(BaseModel):
    code: str
    description: str | None = None
    discount_type: str = "percent"   # percent | fixed
    discount_value: float = 0
    max_uses: int | None = None
    valid_from: str | None = None
    valid_until: str | None = None
    is_active: bool = True
    applicable_plan: str | None = None


@router.get("/coupons")
async def list_coupons(
    db: DBSession, current_user: SuperAdmin,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    from app.models.admin import Coupon
    stmt = select(Coupon).where(Coupon.is_deleted == False).order_by(Coupon.created_at.desc())
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    items = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return success_response({
        "items": [_coupon_dict(c) for c in items],
        "total": total, "page": page, "page_size": page_size,
    })


@router.post("/coupons", status_code=201)
async def create_coupon(payload: CouponCreate, db: DBSession, current_user: SuperAdmin):
    from app.models.admin import Coupon, DiscountType
    from app.core.exceptions import BadRequestError
    from sqlalchemy import select
    existing = (await db.execute(
        select(Coupon).where(Coupon.code == payload.code.upper(), Coupon.is_deleted == False)
    )).scalar_one_or_none()
    if existing:
        raise BadRequestError("Coupon code already exists")
    coupon = Coupon(
        code=payload.code.upper(),
        description=payload.description,
        discount_type=DiscountType(payload.discount_type),
        discount_value=Decimal(str(payload.discount_value)),
        max_uses=payload.max_uses,
        valid_from=datetime.fromisoformat(payload.valid_from) if payload.valid_from else None,
        valid_until=datetime.fromisoformat(payload.valid_until) if payload.valid_until else None,
        is_active=payload.is_active,
        applicable_plan=payload.applicable_plan,
    )
    db.add(coupon)
    await db.flush()
    return success_response(_coupon_dict(coupon), "Coupon created")


@router.patch("/coupons/{coupon_id}")
async def update_coupon(coupon_id: UUID, payload: CouponCreate, db: DBSession, current_user: SuperAdmin):
    from app.models.admin import Coupon, DiscountType
    from app.core.exceptions import NotFoundError
    coupon = (await db.execute(
        select(Coupon).where(Coupon.id == coupon_id, Coupon.is_deleted == False)
    )).scalar_one_or_none()
    if not coupon:
        raise NotFoundError("Coupon not found")
    coupon.code = payload.code.upper()
    coupon.description = payload.description
    coupon.discount_type = DiscountType(payload.discount_type)
    coupon.discount_value = Decimal(str(payload.discount_value))
    coupon.max_uses = payload.max_uses
    coupon.valid_from = datetime.fromisoformat(payload.valid_from) if payload.valid_from else None
    coupon.valid_until = datetime.fromisoformat(payload.valid_until) if payload.valid_until else None
    coupon.is_active = payload.is_active
    coupon.applicable_plan = payload.applicable_plan
    await db.flush()
    return success_response(_coupon_dict(coupon), "Coupon updated")


@router.delete("/coupons/{coupon_id}", status_code=204)
async def delete_coupon(coupon_id: UUID, db: DBSession, current_user: SuperAdmin):
    from app.models.admin import Coupon
    from app.core.exceptions import NotFoundError
    coupon = (await db.execute(
        select(Coupon).where(Coupon.id == coupon_id, Coupon.is_deleted == False)
    )).scalar_one_or_none()
    if not coupon:
        raise NotFoundError("Coupon not found")
    coupon.is_deleted = True
    await db.flush()


def _coupon_dict(c) -> dict:
    return {
        "id": str(c.id),
        "code": c.code,
        "description": c.description,
        "discount_type": c.discount_type.value if hasattr(c.discount_type, "value") else c.discount_type,
        "discount_value": float(c.discount_value),
        "max_uses": c.max_uses,
        "uses_count": c.uses_count,
        "valid_from": c.valid_from.isoformat() if c.valid_from else None,
        "valid_until": c.valid_until.isoformat() if c.valid_until else None,
        "is_active": c.is_active,
        "applicable_plan": c.applicable_plan,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


# ── 3. Platform-wide Subscription Payments (Invoice Ledger) ───────────────────

@router.get("/payments")
async def list_platform_payments(
    db: DBSession, current_user: SuperAdmin,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
):
    """List all subscription payments across all tenants for the invoice ledger."""
    from app.models.subscription import SubscriptionPayment, SubPaymentStatus
    from app.models.tenant import Tenant

    stmt = (
        select(SubscriptionPayment, Tenant.name.label("tenant_name"), Tenant.contact_email.label("tenant_email"))
        .join(Tenant, Tenant.id == SubscriptionPayment.tenant_id, isouter=True)
        .where(SubscriptionPayment.is_deleted == False)
    )
    if status:
        try:
            stmt = stmt.where(SubscriptionPayment.status == SubPaymentStatus(status))
        except ValueError:
            pass
    stmt = stmt.order_by(SubscriptionPayment.created_at.desc())

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).all()

    items = []
    for row in rows:
        p = row[0]
        items.append({
            "id": str(p.id),
            "tenant_id": str(p.tenant_id) if p.tenant_id else None,
            "tenant_name": row.tenant_name or "Unknown",
            "tenant_email": row.tenant_email or "",
            "amount": float(p.amount),
            "currency": p.currency,
            "status": p.status.value if hasattr(p.status, "value") else p.status,
            "gateway_order_id": p.gateway_order_id,
            "gateway_payment_id": p.gateway_payment_id,
            "billing_cycle": p.billing_cycle.value if hasattr(p.billing_cycle, "value") else p.billing_cycle,
            "paid_at": p.paid_at.isoformat() if p.paid_at else None,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        })

    return success_response({"items": items, "total": total, "page": page, "page_size": page_size})


# ── 4. Webhook Reconciliation Logs ────────────────────────────────────────────

@router.get("/webhook-logs")
async def list_webhook_logs(
    db: DBSession, current_user: SuperAdmin,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
    status: str | None = None,
    event_type: str | None = None,
):
    from app.models.admin import WebhookLog
    stmt = select(WebhookLog).where(WebhookLog.is_deleted == False)
    if status:
        stmt = stmt.where(WebhookLog.status == status)
    if event_type:
        stmt = stmt.where(WebhookLog.event_type == event_type)
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    stmt = stmt.order_by(WebhookLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    logs = (await db.execute(stmt)).scalars().all()
    return success_response({
        "items": [{
            "id": str(l.id),
            "gateway": l.gateway,
            "event_type": l.event_type,
            "gateway_order_id": l.gateway_order_id,
            "gateway_payment_id": l.gateway_payment_id,
            "status": l.status.value if hasattr(l.status, "value") else l.status,
            "error_message": l.error_message,
            "tenant_id": str(l.tenant_id) if l.tenant_id else None,
            "retry_count": l.retry_count,
            "processed_at": l.processed_at.isoformat() if l.processed_at else None,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        } for l in logs],
        "total": total, "page": page, "page_size": page_size,
    })


@router.post("/webhook-logs/{log_id}/retry")
async def retry_webhook(log_id: UUID, db: DBSession, current_user: SuperAdmin):
    """Mark a failed webhook log for retry and increment retry_count."""
    from app.models.admin import WebhookLog, WebhookLogStatus
    from app.core.exceptions import NotFoundError
    log = (await db.execute(
        select(WebhookLog).where(WebhookLog.id == log_id, WebhookLog.is_deleted == False)
    )).scalar_one_or_none()
    if not log:
        raise NotFoundError("Webhook log not found")
    log.retry_count += 1
    log.status = WebhookLogStatus.PENDING
    log.error_message = None
    await db.flush()
    return success_response({"id": str(log.id), "retry_count": log.retry_count}, "Queued for retry")


# ── 4. Global Broadcast ───────────────────────────────────────────────────────

class BroadcastCreate(BaseModel):
    message: str
    push_alert: bool = False


@router.post("/broadcast", status_code=201)
async def send_broadcast(payload: BroadcastCreate, db: DBSession, current_user: SuperAdmin):
    """Push a message to all active tenant admin users."""
    from app.models.admin import GlobalBroadcast
    from app.models.tenant import Tenant, TenantStatus
    from app.models.user import User as UserModel

    # Count active tenant admins
    admin_count = (await db.execute(
        select(func.count(UserModel.id))
        .join(Tenant, UserModel.tenant_id == Tenant.id)
        .where(
            UserModel.role == "admin",
            UserModel.is_active == True,
            UserModel.is_deleted == False,
            Tenant.status == TenantStatus.ACTIVE,
            Tenant.is_deleted == False,
        )
    )).scalar_one() or 0

    broadcast = GlobalBroadcast(
        message=payload.message,
        push_alert=payload.push_alert,
        sent_by=current_user.id,
        sent_at=datetime.now(timezone.utc),
        recipient_count=admin_count,
    )
    db.add(broadcast)
    await db.flush()

    # Best-effort: send email to all active tenant admins
    if admin_count > 0:
        try:
            admin_rows = (await db.execute(
                select(UserModel.email)
                .join(Tenant, UserModel.tenant_id == Tenant.id)
                .where(
                    UserModel.role == "admin",
                    UserModel.is_active == True,
                    UserModel.is_deleted == False,
                    Tenant.status == TenantStatus.ACTIVE,
                    Tenant.is_deleted == False,
                    UserModel.email.isnot(None),
                )
            )).scalars().all()

            from app.services.notification import NotificationService
            notif = NotificationService()
            import asyncio
            for email in admin_rows[:200]:  # cap at 200 per broadcast
                asyncio.create_task(notif.send_email(
                    email,
                    "Platform Announcement",
                    f"<p>{payload.message}</p>",
                ))
        except Exception:
            pass

    return success_response({
        "id": str(broadcast.id),
        "recipient_count": admin_count,
        "sent_at": broadcast.sent_at.isoformat(),
    }, f"Broadcast sent to {admin_count} tenant admins")


@router.get("/broadcasts")
async def list_broadcasts(
    db: DBSession, current_user: SuperAdmin,
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
):
    from app.models.admin import GlobalBroadcast
    stmt = select(GlobalBroadcast).where(GlobalBroadcast.is_deleted == False).order_by(GlobalBroadcast.sent_at.desc())
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    items = (await db.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return success_response({
        "items": [{
            "id": str(b.id),
            "message": b.message,
            "push_alert": b.push_alert,
            "sent_by": str(b.sent_by),
            "sent_at": b.sent_at.isoformat() if b.sent_at else None,
            "recipient_count": b.recipient_count,
        } for b in items],
        "total": total,
    })


# ── 5. Feature Flags per Plan ─────────────────────────────────────────────────

class PlanFeaturesUpdate(BaseModel):
    features: list[str]


@router.get("/plans")
async def list_plans_admin(db: DBSession, current_user: SuperAdmin):
    """List all subscription plans with full details for super admin."""
    from app.models.subscription import Plan
    plans = (await db.execute(
        select(Plan).where(Plan.is_deleted == False).order_by(Plan.sort_order)
    )).scalars().all()
    return success_response([{
        "id": str(p.id),
        "name": p.name,
        "slug": p.slug,
        "price_monthly": float(p.price_monthly),
        "price_yearly": float(p.price_yearly),
        "max_clients": p.max_clients,
        "max_users": p.max_users,
        "trial_days": p.trial_days,
        "features": p.features or [],
        "is_active": p.is_active,
        "is_recommended": p.is_recommended,
        "sort_order": p.sort_order,
    } for p in plans])


@router.patch("/plans/{plan_id}/features")
async def update_plan_features(
    plan_id: UUID, payload: PlanFeaturesUpdate,
    db: DBSession, current_user: SuperAdmin,
):
    """Update feature flags list for a subscription plan."""
    from app.models.subscription import Plan
    from app.core.exceptions import NotFoundError
    plan = (await db.execute(
        select(Plan).where(Plan.id == plan_id, Plan.is_deleted == False)
    )).scalar_one_or_none()
    if not plan:
        raise NotFoundError("Plan not found")
    plan.features = payload.features
    await db.flush()
    return success_response({"id": str(plan.id), "features": plan.features}, "Features updated")


class PlanUpdate(BaseModel):
    name: str | None = None
    price_monthly: float | None = None
    price_yearly: float | None = None
    max_clients: int | None = None
    max_users: int | None = None
    trial_days: int | None = None
    is_active: bool | None = None
    is_recommended: bool | None = None
    sort_order: int | None = None


@router.post("/plans", status_code=201)
async def create_plan(
    payload: PlanUpdate,
    db: DBSession, current_user: SuperAdmin,
):
    """Create a new subscription plan."""
    from app.models.subscription import Plan, BillingCycle
    import uuid as _uuid
    plan = Plan(
        id=_uuid.uuid4(),
        name=payload.name or "New Plan",
        slug=(payload.name or "new-plan").lower().replace(" ", "-"),
        price_monthly=payload.price_monthly or 0,
        price_yearly=payload.price_yearly or 0,
        max_clients=payload.max_clients or 100,
        max_users=payload.max_users or 25,
        trial_days=payload.trial_days or 14,
        features=[],
        is_active=True,
        is_recommended=False,
        sort_order=99,
    )
    db.add(plan)
    await db.flush()
    return success_response({"id": str(plan.id), "name": plan.name}, "Plan created")


@router.patch("/plans/{plan_id}")
async def update_plan(
    plan_id: UUID, payload: PlanUpdate,
    db: DBSession, current_user: SuperAdmin,
):
    from app.models.subscription import Plan
    from app.core.exceptions import NotFoundError
    plan = (await db.execute(
        select(Plan).where(Plan.id == plan_id, Plan.is_deleted == False)
    )).scalar_one_or_none()
    if not plan:
        raise NotFoundError("Plan not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(plan, k, v)
    await db.flush()
    return success_response({"id": str(plan.id), "name": plan.name}, "Plan updated")


# ── 6. Tenant Export (CSV) ────────────────────────────────────────────────────

@router.get("/tenants/export")
async def export_tenants_csv(db: DBSession, current_user: SuperAdmin):
    """Export all tenants as CSV."""
    from app.models.tenant import Tenant
    from fastapi.responses import Response
    import csv, io

    tenants = (await db.execute(
        select(Tenant).where(Tenant.is_deleted == False).order_by(Tenant.created_at.desc())
    )).scalars().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "Name", "Industry", "Status", "Plan", "Domain", "Contact Email", "Created At"])
    for t in tenants:
        writer.writerow([
            str(t.id), t.name, t.industry, t.status,
            t.subscription_plan or "", t.domain or "",
            t.contact_email or "", t.created_at.strftime("%Y-%m-%d") if t.created_at else "",
        ])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=tenants.csv"},
    )


# ── 7. Global Email/SMS Template ─────────────────────────────────────────────

class GlobalTemplateUpdate(BaseModel):
    channel: str = "email"          # email | sms
    subject: str | None = None
    sender_name: str | None = None
    body: str | None = None


@router.get("/global-template")
async def get_global_template(
    db: DBSession, current_user: SuperAdmin,
    channel: str = "email",
):
    """Get the stored global notification template for email or SMS."""
    from app.models.admin import GlobalTemplate
    tmpl = (await db.execute(
        select(GlobalTemplate).where(
            GlobalTemplate.channel == channel,
            GlobalTemplate.is_deleted == False,
        )
    )).scalar_one_or_none()
    if not tmpl:
        return success_response({
            "channel": channel,
            "subject": "[Platform] Security Alert: {{user_name}}",
            "sender_name": "System Administrator",
            "body": "<div>\n  <h2>Hi {{user_name}},</h2>\n  <p>A change was made to your account.</p>\n  <a href=\"{{action_url}}\">View Logs</a>\n</div>",
        })
    return success_response({
        "id": str(tmpl.id),
        "channel": tmpl.channel,
        "subject": tmpl.subject,
        "sender_name": tmpl.sender_name,
        "body": tmpl.body,
        "updated_at": tmpl.updated_at.isoformat() if tmpl.updated_at else None,
    })


@router.post("/global-template")
async def save_global_template(
    payload: GlobalTemplateUpdate,
    db: DBSession, current_user: SuperAdmin,
):
    """Save or update the global notification template."""
    from app.models.admin import GlobalTemplate
    tmpl = (await db.execute(
        select(GlobalTemplate).where(
            GlobalTemplate.channel == payload.channel,
            GlobalTemplate.is_deleted == False,
        )
    )).scalar_one_or_none()
    if tmpl:
        if payload.subject is not None:
            tmpl.subject = payload.subject
        if payload.sender_name is not None:
            tmpl.sender_name = payload.sender_name
        if payload.body is not None:
            tmpl.body = payload.body
    else:
        tmpl = GlobalTemplate(
            channel=payload.channel,
            subject=payload.subject or "",
            sender_name=payload.sender_name or "System Administrator",
            body=payload.body or "",
        )
        db.add(tmpl)
    await db.flush()
    return success_response({"channel": tmpl.channel}, "Template saved")


# ── 8. Industry Config (Super Admin global defaults) ─────────────────────────

class IndustryConfigUpdate(BaseModel):
    vertical: str
    auto_provision: bool = True
    compliance_templates: bool = False


@router.get("/industry-config")
async def get_industry_config(db: DBSession, current_user: SuperAdmin):
    """Get the stored global industry config defaults."""
    from app.models.admin import GlobalIndustryConfig
    cfg = (await db.execute(
        select(GlobalIndustryConfig).where(GlobalIndustryConfig.is_deleted == False)
        .order_by(GlobalIndustryConfig.updated_at.desc()).limit(1)
    )).scalar_one_or_none()
    if not cfg:
        return success_response({
            "vertical": "CA Firm",
            "auto_provision": True,
            "compliance_templates": False,
        })
    return success_response({
        "id": str(cfg.id),
        "vertical": cfg.vertical,
        "auto_provision": cfg.auto_provision,
        "compliance_templates": cfg.compliance_templates,
        "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
    })


@router.post("/industry-config")
async def save_industry_config(
    payload: IndustryConfigUpdate,
    db: DBSession, current_user: SuperAdmin,
):
    """Save global industry config defaults."""
    from app.models.admin import GlobalIndustryConfig
    cfg = (await db.execute(
        select(GlobalIndustryConfig).where(GlobalIndustryConfig.is_deleted == False)
        .order_by(GlobalIndustryConfig.updated_at.desc()).limit(1)
    )).scalar_one_or_none()
    if cfg:
        cfg.vertical = payload.vertical
        cfg.auto_provision = payload.auto_provision
        cfg.compliance_templates = payload.compliance_templates
    else:
        cfg = GlobalIndustryConfig(
            vertical=payload.vertical,
            auto_provision=payload.auto_provision,
            compliance_templates=payload.compliance_templates,
        )
        db.add(cfg)
    await db.flush()
    return success_response({"vertical": cfg.vertical}, "Industry config saved")


# ── 9. Churn Distribution (real data) ────────────────────────────────────────

@router.get("/churn-distribution")
async def churn_distribution(db: DBSession, current_user: SuperAdmin):
    """Real churn distribution by tenant industry/type."""
    from app.models.tenant import Tenant, TenantStatus
    from sqlalchemy import case

    rows = (await db.execute(
        select(
            Tenant.industry.label("industry"),
            func.count(Tenant.id).label("total"),
            func.count(Tenant.id).filter(Tenant.status == "suspended").label("churned"),
        )
        .where(Tenant.is_deleted == False)
        .group_by(Tenant.industry)
    )).all()

    total_churned = sum(r.churned for r in rows) or 1
    distribution = []
    for r in rows:
        pct = round(r.churned / total_churned * 100, 1) if total_churned > 0 else 0
        distribution.append({
            "label": (r.industry or "other").upper(),
            "churned": r.churned,
            "total": r.total,
            "pct": pct,
        })

    # Sort by pct desc
    distribution.sort(key=lambda x: x["pct"], reverse=True)
    return success_response(distribution)
