"""
SaaS Subscription & Billing endpoints.
All routes are tenant-scoped via X-Tenant-ID header.
"""
import hmac
import hashlib
import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, func

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.config import settings
from app.core.exceptions import NotFoundError, BadRequestError
from app.core.permissions import has_role, Role
from app.models.user import User
from app.models.subscription import (
    Plan, TenantSubscription, SubscriptionPayment,
    SubscriptionStatus, BillingCycle, SubPaymentStatus,
)
from app.utils.response import success_response

router = APIRouter()

AdminOrAbove = Annotated[User, Depends(has_role(Role.ADMIN, Role.SUPER_ADMIN))]
AnyUser      = Annotated[User, Depends(get_current_user)]


# ── helpers ───────────────────────────────────────────────────────────────────

def _plan_dict(p: Plan) -> dict:
    return {
        "id": str(p.id),
        "name": p.name,
        "slug": p.slug,
        "price_monthly": float(p.price_monthly),
        "price_yearly": float(p.price_yearly),
        "max_clients": p.max_clients,
        "max_users": p.max_users,
        "trial_days": p.trial_days,
        "features": p.features or [],
        "is_recommended": p.is_recommended,
        "sort_order": p.sort_order,
    }


def _sub_dict(s: TenantSubscription) -> dict:
    return {
        "id": str(s.id),
        "tenant_id": str(s.tenant_id),
        "plan_id": str(s.plan_id),
        "plan": _plan_dict(s.plan) if s.plan else None,
        "status": s.status.value if s.status else None,
        "billing_cycle": s.billing_cycle.value if s.billing_cycle else None,
        "start_date": s.start_date.isoformat() if s.start_date else None,
        "end_date": s.end_date.isoformat() if s.end_date else None,
        "trial_end": s.trial_end.isoformat() if s.trial_end else None,
        "cancelled_at": s.cancelled_at.isoformat() if s.cancelled_at else None,
        "cancel_reason": s.cancel_reason,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


def _payment_dict(p: SubscriptionPayment) -> dict:
    return {
        "id": str(p.id),
        "subscription_id": str(p.subscription_id),
        "amount": float(p.amount),
        "currency": p.currency,
        "status": p.status.value if p.status else None,
        "payment_gateway": p.payment_gateway,
        "gateway_order_id": p.gateway_order_id,
        "gateway_payment_id": p.gateway_payment_id,
        "billing_cycle": p.billing_cycle.value if p.billing_cycle else None,
        "paid_at": p.paid_at.isoformat() if p.paid_at else None,
        "notes": p.notes,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


async def _get_active_sub(tenant_id, db) -> TenantSubscription | None:
    stmt = (
        select(TenantSubscription)
        .where(
            TenantSubscription.tenant_id == tenant_id,
            TenantSubscription.is_deleted == False,
            TenantSubscription.status.in_([
                SubscriptionStatus.TRIAL,
                SubscriptionStatus.ACTIVE,
            ]),
        )
        .order_by(TenantSubscription.created_at.desc())
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


# ── Plan limit enforcement (imported by clients.py / users.py) ────────────────

async def check_client_limit(tenant_id, db) -> None:
    """Raise 403 if tenant has reached their plan's max_clients."""
    from sqlalchemy.orm import joinedload
    stmt = (
        select(TenantSubscription)
        .options(joinedload(TenantSubscription.plan))
        .where(
            TenantSubscription.tenant_id == tenant_id,
            TenantSubscription.is_deleted == False,
            TenantSubscription.status.in_([
                SubscriptionStatus.TRIAL,
                SubscriptionStatus.ACTIVE,
            ]),
        )
        .order_by(TenantSubscription.created_at.desc())
        .limit(1)
    )
    sub = (await db.execute(stmt)).scalar_one_or_none()
    if not sub or not sub.plan:
        return  # no subscription = free tier, allow
    from app.models.client import Client
    count_r = await db.execute(
        select(func.count()).where(
            Client.tenant_id == tenant_id,
            Client.is_deleted == False,
        )
    )
    count = count_r.scalar_one()
    if count >= sub.plan.max_clients:
        raise HTTPException(
            status_code=403,
            detail=f"Client limit reached ({sub.plan.max_clients}). Upgrade your plan.",
        )


async def check_user_limit(tenant_id, db) -> None:
    """Raise 403 if tenant has reached their plan's max_users."""
    from sqlalchemy.orm import joinedload
    stmt = (
        select(TenantSubscription)
        .options(joinedload(TenantSubscription.plan))
        .where(
            TenantSubscription.tenant_id == tenant_id,
            TenantSubscription.is_deleted == False,
            TenantSubscription.status.in_([
                SubscriptionStatus.TRIAL,
                SubscriptionStatus.ACTIVE,
            ]),
        )
        .order_by(TenantSubscription.created_at.desc())
        .limit(1)
    )
    sub = (await db.execute(stmt)).scalar_one_or_none()
    if not sub or not sub.plan:
        return
    from app.models.user import User as UserModel
    count_r = await db.execute(
        select(func.count()).where(
            UserModel.tenant_id == tenant_id,
            UserModel.is_deleted == False,
            UserModel.role != 'client',
        )
    )
    count = count_r.scalar_one()
    if count >= sub.plan.max_users:
        raise HTTPException(
            status_code=403,
            detail=f"User limit reached ({sub.plan.max_users}). Upgrade your plan.",
        )


# ── GET /plans ─────────────────────────────────────────────────────────────────

@router.get("/plans")
async def list_plans(db: DBSession):
    """Public — list all active plans."""
    stmt = select(Plan).where(Plan.is_active == True, Plan.is_deleted == False).order_by(Plan.sort_order)
    plans = (await db.execute(stmt)).scalars().all()
    return success_response([_plan_dict(p) for p in plans])


# ── GET /me ────────────────────────────────────────────────────────────────────

@router.get("/me")
async def get_my_subscription(db: DBSession, tenant_id: TenantID, current_user: AnyUser):
    """Current tenant's active subscription."""
    stmt = (
        select(TenantSubscription)
        .where(
            TenantSubscription.tenant_id == tenant_id,
            TenantSubscription.is_deleted == False,
        )
        .order_by(TenantSubscription.created_at.desc())
        .limit(1)
    )
    sub = (await db.execute(stmt)).scalar_one_or_none()
    if not sub:
        return success_response(None, "No subscription found")
    # eager-load plan
    plan = (await db.execute(select(Plan).where(Plan.id == sub.plan_id))).scalar_one_or_none()
    sub.plan = plan
    return success_response(_sub_dict(sub))


# ── POST /subscribe ────────────────────────────────────────────────────────────

@router.post("/subscribe", status_code=201)
async def subscribe(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    plan_id: str = "",
    billing_cycle: str = "monthly",
):
    """
    Start a trial subscription for the given plan.
    Payment is not required for trial — call /payments/create-order to pay.
    """
    plan = (await db.execute(select(Plan).where(Plan.id == plan_id, Plan.is_active == True))).scalar_one_or_none()
    if not plan:
        raise NotFoundError("Plan not found")

    # Cancel any existing active subscription
    existing = await _get_active_sub(tenant_id, db)
    if existing:
        existing.status = SubscriptionStatus.CANCELLED
        existing.cancelled_at = datetime.now(timezone.utc)
        existing.cancel_reason = "Replaced by new subscription"

    now = datetime.now(timezone.utc)
    trial_end = now + timedelta(days=plan.trial_days) if plan.trial_days > 0 else None

    sub = TenantSubscription(
        tenant_id=tenant_id,
        plan_id=plan.id,
        status=SubscriptionStatus.TRIAL if plan.trial_days > 0 else SubscriptionStatus.ACTIVE,
        billing_cycle=BillingCycle.YEARLY if billing_cycle == "yearly" else BillingCycle.MONTHLY,
        start_date=now,
        trial_end=trial_end,
        end_date=trial_end,
    )
    db.add(sub)
    await db.flush()

    sub.plan = plan
    return success_response(_sub_dict(sub), "Subscription started")


# ── POST /upgrade ──────────────────────────────────────────────────────────────

@router.post("/upgrade")
async def upgrade_plan(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    plan_id: str = "",
    billing_cycle: str = "monthly",
):
    """Upgrade or downgrade to a different plan."""
    plan = (await db.execute(select(Plan).where(Plan.id == plan_id, Plan.is_active == True))).scalar_one_or_none()
    if not plan:
        raise NotFoundError("Plan not found")

    sub = await _get_active_sub(tenant_id, db)
    if not sub:
        raise BadRequestError("No active subscription to upgrade. Use /subscribe first.")

    sub.plan_id = plan.id
    sub.billing_cycle = BillingCycle.YEARLY if billing_cycle == "yearly" else BillingCycle.MONTHLY
    await db.flush()

    sub.plan = plan
    return success_response(_sub_dict(sub), "Plan upgraded")


# ── POST /cancel ───────────────────────────────────────────────────────────────

@router.post("/cancel")
async def cancel_subscription(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    reason: str = "",
):
    """Cancel the current active subscription."""
    sub = await _get_active_sub(tenant_id, db)
    if not sub:
        raise NotFoundError("No active subscription found")

    sub.status = SubscriptionStatus.CANCELLED
    sub.cancelled_at = datetime.now(timezone.utc)
    sub.cancel_reason = reason or "Cancelled by user"
    await db.flush()

    plan = (await db.execute(select(Plan).where(Plan.id == sub.plan_id))).scalar_one_or_none()
    sub.plan = plan
    return success_response(_sub_dict(sub), "Subscription cancelled")


# ── POST /payments/create-order ───────────────────────────────────────────────

@router.post("/payments/create-order", status_code=201)
async def create_payment_order(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    plan_id: str = "",
    billing_cycle: str = "monthly",
):
    """Create a Razorpay order for a subscription payment."""
    plan = (await db.execute(select(Plan).where(Plan.id == plan_id, Plan.is_active == True))).scalar_one_or_none()
    if not plan:
        raise NotFoundError("Plan not found")

    amount = plan.price_yearly if billing_cycle == "yearly" else plan.price_monthly
    if amount <= 0:
        raise BadRequestError("Free plan does not require payment")

    # Get or create subscription
    sub = await _get_active_sub(tenant_id, db)
    if not sub:
        now = datetime.now(timezone.utc)
        sub = TenantSubscription(
            tenant_id=tenant_id,
            plan_id=plan.id,
            status=SubscriptionStatus.TRIAL,
            billing_cycle=BillingCycle.YEARLY if billing_cycle == "yearly" else BillingCycle.MONTHLY,
            start_date=now,
        )
        db.add(sub)
        await db.flush()

    # Create Razorpay order
    from app.integrations.razorpay import RazorpayClient
    razorpay = RazorpayClient()
    amount_paise = int(amount * 100)
    order = await razorpay.create_order(
        amount=amount_paise,
        currency="INR",
        receipt=f"sub_{str(sub.id)[:8]}",
    )

    # Record pending payment
    payment = SubscriptionPayment(
        tenant_id=tenant_id,
        subscription_id=sub.id,
        amount=amount,
        currency="INR",
        status=SubPaymentStatus.PENDING,
        payment_gateway="razorpay",
        gateway_order_id=order.get("id"),
        billing_cycle=BillingCycle.YEARLY if billing_cycle == "yearly" else BillingCycle.MONTHLY,
    )
    db.add(payment)
    await db.flush()

    return success_response({
        "order_id": order.get("id"),
        "amount": amount_paise,
        "currency": "INR",
        "payment_id": str(payment.id),
        "subscription_id": str(sub.id),
        "key_id": settings.RAZORPAY_KEY_ID,
    }, "Order created")


# ── POST /payments/verify ─────────────────────────────────────────────────────

@router.post("/payments/verify")
async def verify_payment(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    payment_id: str = "",
    razorpay_order_id: str = "",
    razorpay_payment_id: str = "",
    razorpay_signature: str = "",
):
    """Verify Razorpay payment signature and activate subscription."""
    # Verify signature using HMAC-SHA256
    key_secret = settings.RAZORPAY_KEY_SECRET
    if key_secret:
        expected = hmac.new(
            key_secret.encode(),
            f"{razorpay_order_id}|{razorpay_payment_id}".encode(),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, razorpay_signature):
            raise BadRequestError("Payment signature verification failed")

    # Find the pending payment record
    stmt = select(SubscriptionPayment).where(
        SubscriptionPayment.id == payment_id,
        SubscriptionPayment.tenant_id == tenant_id,
        SubscriptionPayment.is_deleted == False,
    )
    payment = (await db.execute(stmt)).scalar_one_or_none()
    if not payment:
        raise NotFoundError("Payment record not found")

    # Update payment
    payment.status = SubPaymentStatus.SUCCESS
    payment.gateway_payment_id = razorpay_payment_id
    payment.gateway_signature = razorpay_signature
    payment.paid_at = datetime.now(timezone.utc)

    # Activate subscription
    sub = (await db.execute(
        select(TenantSubscription).where(TenantSubscription.id == payment.subscription_id)
    )).scalar_one_or_none()

    if sub:
        now = datetime.now(timezone.utc)
        sub.status = SubscriptionStatus.ACTIVE
        if payment.billing_cycle == BillingCycle.YEARLY:
            sub.end_date = now + timedelta(days=365)
        else:
            sub.end_date = now + timedelta(days=30)
        sub.start_date = now

    await db.flush()

    plan = (await db.execute(select(Plan).where(Plan.id == sub.plan_id))).scalar_one_or_none() if sub else None
    if sub:
        sub.plan = plan

    return success_response({
        "payment": _payment_dict(payment),
        "subscription": _sub_dict(sub) if sub else None,
    }, "Payment verified — subscription activated")


# ── GET /payments/history ─────────────────────────────────────────────────────

@router.get("/payments/history")
async def payment_history(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    page: int = 1,
    page_size: int = 20,
):
    """Subscription payment history for this tenant."""
    offset = (page - 1) * page_size
    stmt = (
        select(SubscriptionPayment)
        .where(
            SubscriptionPayment.tenant_id == tenant_id,
            SubscriptionPayment.is_deleted == False,
        )
        .order_by(SubscriptionPayment.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    payments = (await db.execute(stmt)).scalars().all()

    total_r = await db.execute(
        select(func.count()).where(
            SubscriptionPayment.tenant_id == tenant_id,
            SubscriptionPayment.is_deleted == False,
        )
    )
    total = total_r.scalar_one()

    return success_response({
        "items": [_payment_dict(p) for p in payments],
        "total": total,
        "page": page,
        "page_size": page_size,
    })


# ── POST /webhooks/razorpay ───────────────────────────────────────────────────

@router.post("/webhooks/razorpay")
async def razorpay_subscription_webhook(request: Request, db: DBSession):
    """
    Razorpay webhook for subscription events.
    Verifies X-Razorpay-Signature header.
    """
    body = await request.body()
    sig  = request.headers.get("X-Razorpay-Signature", "")
    secret = settings.RAZORPAY_KEY_SECRET

    if secret and sig:
        expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig):
            raise HTTPException(status_code=400, detail="Invalid webhook signature")

    import json
    event = json.loads(body)
    event_type = event.get("event", "")

    from app.models.admin import WebhookLog, WebhookLogStatus
    import json as _json

    log_status = WebhookLogStatus.PENDING
    error_msg = None
    order_id_for_log = None
    payment_id_for_log = None
    tenant_id_for_log = None

    try:
        if event_type == "payment.captured":
            entity = event.get("payload", {}).get("payment", {}).get("entity", {})
            order_id = entity.get("order_id")
            payment_id_gw = entity.get("id")
            order_id_for_log = order_id
            payment_id_for_log = payment_id_gw

            stmt = select(SubscriptionPayment).where(
                SubscriptionPayment.gateway_order_id == order_id,
                SubscriptionPayment.is_deleted == False,
            )
            payment = (await db.execute(stmt)).scalar_one_or_none()
            if payment and payment.status != SubPaymentStatus.SUCCESS:
                payment.status = SubPaymentStatus.SUCCESS
                payment.gateway_payment_id = payment_id_gw
                payment.paid_at = datetime.now(timezone.utc)
                tenant_id_for_log = payment.tenant_id

                sub = (await db.execute(
                    select(TenantSubscription).where(TenantSubscription.id == payment.subscription_id)
                )).scalar_one_or_none()
                if sub:
                    now = datetime.now(timezone.utc)
                    sub.status = SubscriptionStatus.ACTIVE
                    sub.end_date = now + timedelta(days=365 if payment.billing_cycle == BillingCycle.YEARLY else 30)
            log_status = WebhookLogStatus.SUCCESS

        elif event_type == "payment.failed":
            entity = event.get("payload", {}).get("payment", {}).get("entity", {})
            order_id = entity.get("order_id")
            order_id_for_log = order_id
            stmt = select(SubscriptionPayment).where(
                SubscriptionPayment.gateway_order_id == order_id,
                SubscriptionPayment.is_deleted == False,
            )
            payment = (await db.execute(stmt)).scalar_one_or_none()
            if payment:
                payment.status = SubPaymentStatus.FAILED
                tenant_id_for_log = payment.tenant_id
            log_status = WebhookLogStatus.FAILURE
            error_msg = "Payment failed event received"
        else:
            log_status = WebhookLogStatus.SUCCESS

    except Exception as exc:
        log_status = WebhookLogStatus.FAILURE
        error_msg = str(exc)

    # Persist webhook log
    try:
        wl = WebhookLog(
            gateway="razorpay",
            event_type=event_type,
            gateway_order_id=order_id_for_log,
            gateway_payment_id=payment_id_for_log,
            status=log_status,
            raw_payload=_json.dumps(event)[:4000],
            error_message=error_msg,
            tenant_id=tenant_id_for_log,
            processed_at=datetime.now(timezone.utc),
        )
        db.add(wl)
    except Exception:
        pass

    await db.flush()
    return {"success": True}
