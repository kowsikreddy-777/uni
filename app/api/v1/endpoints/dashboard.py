"""
Dashboard endpoints — Practive-style SaaS dashboard.
All queries are tenant-scoped and optimized.
"""
from typing import Annotated
from fastapi import APIRouter, Depends
from sqlalchemy import select, func, cast, String, and_, case
from datetime import datetime, timezone, timedelta, date
import uuid

from app.api.deps import DBSession, TenantID
from app.core.permissions import has_role, Role
from app.models.user import User
from app.models.client import Client
from app.models.task import Task, TaskStatus
from app.models.billing import Invoice, Payment, InvoiceStatus, PaymentStatus
from app.models.timesheet import TimeEntry
from app.utils.response import success_response

router = APIRouter()
StaffOrAbove = Annotated[User, Depends(has_role(
    Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN
))]


def _tid(tenant_id: str) -> uuid.UUID:
    if isinstance(tenant_id, uuid.UUID):
        return tenant_id
    return uuid.UUID(str(tenant_id))


def _ago(dt) -> str:
    """Human-readable relative time string."""
    if not dt:
        return "—"
    now = datetime.now(timezone.utc)
    diff = now - dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else now - dt
    s = int(diff.total_seconds())
    if s < 60: return "just now"
    if s < 3600: return f"{s // 60}m ago"
    if s < 86400: return f"{s // 3600}h ago"
    return f"{s // 86400}d ago"


# ── 1. Summary ────────────────────────────────────────────────────────────────
@router.get("/summary")
async def dashboard_summary(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    import json
    from fastapi import Request
    from starlette.requests import Request as StarletteRequest

    now = datetime.now(timezone.utc)
    tid = _tid(tenant_id)

    # Try Redis cache (10s TTL — near real-time)
    cache_key = f"dashboard:summary:{tenant_id}"
    try:
        from app.db.redis import get_redis
        redis = await get_redis()
        if redis:
            cached = await redis.get(cache_key)
            if cached:
                return success_response(json.loads(cached), "Dashboard summary (cached)")
    except Exception:
        redis = None
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last_month_start = (month_start - timedelta(days=1)).replace(day=1)

    # Clients
    total_clients = (await db.execute(
        select(func.count(Client.id)).where(
            Client.tenant_id == tid, Client.is_deleted == False)
    )).scalar_one() or 0

    new_this_month = (await db.execute(
        select(func.count(Client.id)).where(
            Client.tenant_id == tid, Client.is_deleted == False,
            Client.created_at >= month_start)
    )).scalar_one() or 0

    new_last_month = (await db.execute(
        select(func.count(Client.id)).where(
            Client.tenant_id == tid, Client.is_deleted == False,
            Client.created_at >= last_month_start, Client.created_at < month_start)
    )).scalar_one() or 0

    # Tasks
    task_counts = (await db.execute(
        select(
            func.count(Task.id).label("total"),
            func.sum(case((Task.status.in_([
                TaskStatus.TODO, TaskStatus.IN_PROGRESS,
                TaskStatus.IN_REVIEW, TaskStatus.BLOCKED, TaskStatus.HOLD
            ]), 1), else_=0)).label("active"),
            func.sum(case((Task.status == TaskStatus.COMPLETED, 1), else_=0)).label("completed"),
            func.sum(case((Task.status == TaskStatus.HOLD, 1), else_=0)).label("hold"),
        ).where(Task.tenant_id == tid, Task.is_deleted == False)
    )).one()

    total_tasks = int(task_counts.total or 0)
    active_tasks = int(task_counts.active or 0)
    completed_tasks = int(task_counts.completed or 0)
    hold_tasks = int(task_counts.hold or 0)

    # Need to invoice — completed billable tasks not yet invoiced (Practive parity)
    need_invoice_count = (await db.execute(
        select(func.count(Task.id)).where(
            Task.tenant_id == tid,
            Task.is_deleted == False,
            Task.status == TaskStatus.COMPLETED,
            Task.is_unbilled == True,
        )
    )).scalar_one() or 0

    # Service packages count (Practive parity)
    from app.models.client import ClientServicePackage
    packages_count = (await db.execute(
        select(func.count(ClientServicePackage.id)).where(
            ClientServicePackage.tenant_id == tid,
            ClientServicePackage.is_deleted == False,
        )
    )).scalar_one() or 0

    # Revenue
    revenue_this_month = float((await db.execute(
        select(func.sum(Payment.amount)).where(
            Payment.tenant_id == tid,
            Payment.status == PaymentStatus.SUCCESS,
            Payment.paid_at >= month_start)
    )).scalar_one() or 0)

    revenue_last_month = float((await db.execute(
        select(func.sum(Payment.amount)).where(
            Payment.tenant_id == tid,
            Payment.status == PaymentStatus.SUCCESS,
            Payment.paid_at >= last_month_start,
            Payment.paid_at < month_start)
    )).scalar_one() or 0)

    # Pending invoices
    pending_row = (await db.execute(
        select(
            func.coalesce(func.sum(Invoice.total_amount - Invoice.paid_amount), 0).label("outstanding"),
            func.count(Invoice.id).label("cnt"),
        ).where(
            Invoice.tenant_id == tid, Invoice.is_deleted == False,
            Invoice.status.in_([InvoiceStatus.SENT, InvoiceStatus.OVERDUE, InvoiceStatus.PARTIALLY_PAID])
        )
    )).one()

    # Revenue chart (6 months)
    revenue_chart = []
    for i in range(5, -1, -1):
        target = now - timedelta(days=i * 30)
        m_start = target.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        m_end = now if i == 0 else (m_start + timedelta(days=32)).replace(day=1)

        rev = float((await db.execute(
            select(func.sum(Payment.amount)).where(
                Payment.tenant_id == tid,
                Payment.status == PaymentStatus.SUCCESS,
                Payment.paid_at >= m_start, Payment.paid_at < m_end)
        )).scalar_one() or 0)

        inv_total = float((await db.execute(
            select(func.sum(Invoice.total_amount)).where(
                Invoice.tenant_id == tid, Invoice.is_deleted == False,
                Invoice.issue_date >= m_start, Invoice.issue_date < m_end)
        )).scalar_one() or 0)

        revenue_chart.append({"month": m_start.strftime("%b"), "revenue": rev, "invoiced": inv_total})

    # Task distribution — sorted in a logical display order
    dist_rows = (await db.execute(
        select(cast(Task.status, String).label("status"), func.count(Task.id).label("count"))
        .where(Task.tenant_id == tid, Task.is_deleted == False)
        .group_by(Task.status)
    )).all()

    _status_order = ["in_progress", "in_review", "todo", "hold", "blocked", "completed", "cancelled"]
    dist_map = {r.status.lower(): r.count for r in dist_rows}
    task_distribution = [
        {"status": s, "count": dist_map[s]}
        for s in _status_order if s in dist_map
    ]
    # append any unexpected statuses at the end
    for s, c in dist_map.items():
        if s not in _status_order:
            task_distribution.append({"status": s, "count": c})

    # Recent tasks (5)
    recent_rows = (await db.execute(
        select(Task.id, Task.title, cast(Task.status, String).label("status"),
               cast(Task.priority, String).label("priority"), Task.due_date,
               Client.display_name.label("client_name"),
               User.full_name.label("assigned_to_name"))
        .outerjoin(Client, Task.client_id == Client.id)
        .outerjoin(User, Task.assigned_to == User.id)
        .where(Task.tenant_id == tid, Task.is_deleted == False)
        .order_by(Task.created_at.desc()).limit(5)
    )).all()

    recent_tasks = [{
        "id": str(r.id), "title": r.title,
        "status": r.status.lower(), "priority": r.priority.lower(),
        "due_date": r.due_date.isoformat() if r.due_date else None,
        "client_name": r.client_name or "—",
        "assigned_to_name": r.assigned_to_name or "—",
    } for r in recent_rows]

    # Weekly hours
    week_start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    weekly_hours = []
    for d in range(7):
        ds = week_start + timedelta(days=d)
        de = ds + timedelta(days=1)
        mins = float((await db.execute(
            select(func.sum(TimeEntry.duration_minutes)).where(
                TimeEntry.tenant_id == tid, TimeEntry.is_deleted == False,
                TimeEntry.started_at >= ds, TimeEntry.started_at < de)
        )).scalar_one() or 0)
        bmins = float((await db.execute(
            select(func.sum(TimeEntry.duration_minutes)).where(
                TimeEntry.tenant_id == tid, TimeEntry.is_deleted == False,
                TimeEntry.is_billable == True,
                TimeEntry.started_at >= ds, TimeEntry.started_at < de)
        )).scalar_one() or 0)
        weekly_hours.append({"day": day_names[d], "hours": round(mins / 60, 1), "billable": round(bmins / 60, 1)})

    # % change — show 0 if no baseline (avoids +1500% on fresh data)
    if new_last_month == 0:
        client_change_pct = 0.0 if new_this_month == 0 else 100.0
    else:
        client_change_pct = round((new_this_month - new_last_month) / new_last_month * 100, 1)

    if revenue_last_month == 0:
        revenue_change_pct = 0.0 if revenue_this_month == 0 else 100.0
    else:
        revenue_change_pct = round((revenue_this_month - revenue_last_month) / revenue_last_month * 100, 1)

    result = {
        "stats": {
            "total_clients": total_clients,
            "client_change_pct": client_change_pct,
            "total_tasks": total_tasks,
            "active_tasks": active_tasks,
            "completed_tasks": completed_tasks,
            "hold_tasks": hold_tasks,
            "need_invoice": int(need_invoice_count),
            "packages_count": int(packages_count),
            "revenue_this_month": revenue_this_month,
            "revenue_change_pct": revenue_change_pct,
            "pending_amount": float(pending_row.outstanding or 0),
            "pending_count": int(pending_row.cnt or 0),
        },
        "revenue_chart": revenue_chart,
        "task_distribution": task_distribution,
        "recent_tasks": recent_tasks,
        "weekly_hours": {
            "days": weekly_hours,
            "total_hours": round(sum(d["hours"] for d in weekly_hours), 1),
            "billable_hours": round(sum(d["billable"] for d in weekly_hours), 1),
        },
    }

    # Cache for 10 seconds (near real-time for dev, increase to 60 in production)
    try:
        if redis:
            await redis.setex(cache_key, 10, json.dumps(result))
    except Exception:
        pass

    return success_response(result, "Dashboard summary")


# ── 2. Task Stats (due today / tomorrow / 7 days / overdue) ──────────────────
@router.get("/task-stats")
async def task_stats(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    now = datetime.now(timezone.utc)
    tid = _tid(tenant_id)
    today = now.date()
    tomorrow = today + timedelta(days=1)
    day_after_tomorrow = today + timedelta(days=2)
    week_end = today + timedelta(days=7)

    base = and_(Task.tenant_id == tid, Task.is_deleted == False,
                Task.status != TaskStatus.COMPLETED, Task.status != TaskStatus.CANCELLED)

    due_today = (await db.execute(
        select(func.count(Task.id)).where(base, func.date(Task.due_date) == today)
    )).scalar_one() or 0

    due_tomorrow = (await db.execute(
        select(func.count(Task.id)).where(base, func.date(Task.due_date) == tomorrow)
    )).scalar_one() or 0

    due_7_days = (await db.execute(
        select(func.count(Task.id)).where(
            base, func.date(Task.due_date) >= today, func.date(Task.due_date) <= week_end)
    )).scalar_one() or 0

    overdue = (await db.execute(
        select(func.count(Task.id)).where(
            base, func.date(Task.due_date) < today, Task.due_date.isnot(None))
    )).scalar_one() or 0

    # Status breakdown
    status_rows = (await db.execute(
        select(cast(Task.status, String).label("status"), func.count(Task.id).label("count"))
        .where(Task.tenant_id == tid, Task.is_deleted == False)
        .group_by(Task.status)
    )).all()
    by_status = {r.status.lower(): r.count for r in status_rows}

    return success_response({
        "due_today": int(due_today),
        "due_tomorrow": int(due_tomorrow),
        "due_7_days": int(due_7_days),
        "overdue": int(overdue),
        "todo": by_status.get("todo", 0),
        "in_progress": by_status.get("in_progress", 0),
        "in_review": by_status.get("in_review", 0),
        "hold": by_status.get("hold", 0),
        "completed": by_status.get("completed", 0),
        "blocked": by_status.get("blocked", 0),
    }, "Task stats")


# ── 3. Revenue Chart ──────────────────────────────────────────────────────────
@router.get("/revenue-chart")
async def revenue_chart(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    now = datetime.now(timezone.utc)
    tid = _tid(tenant_id)
    data = []
    for i in range(5, -1, -1):
        target = now - timedelta(days=i * 30)
        m_start = target.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        m_end = now if i == 0 else (m_start + timedelta(days=32)).replace(day=1)

        rev = float((await db.execute(
            select(func.sum(Payment.amount)).where(
                Payment.tenant_id == tid, Payment.status == PaymentStatus.SUCCESS,
                Payment.paid_at >= m_start, Payment.paid_at < m_end)
        )).scalar_one() or 0)

        inv = float((await db.execute(
            select(func.sum(Invoice.total_amount)).where(
                Invoice.tenant_id == tid, Invoice.is_deleted == False,
                Invoice.issue_date >= m_start, Invoice.issue_date < m_end)
        )).scalar_one() or 0)

        data.append({"month": m_start.strftime("%b %Y"), "revenue": rev, "invoiced": inv})

    return success_response(data, "Revenue chart")


# ── 4. Productivity / Best Performers ────────────────────────────────────────
@router.get("/productivity")
async def productivity(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    now = datetime.now(timezone.utc)
    tid = _tid(tenant_id)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    # Top performers: users with most completed tasks this month
    perf_rows = (await db.execute(
        select(
            User.id, User.full_name, User.designation, User.avatar_url,
            func.count(Task.id).label("total_tasks"),
            func.sum(case((Task.status == TaskStatus.COMPLETED, 1), else_=0)).label("completed"),
        )
        .join(Task, and_(Task.assigned_to == User.id, Task.is_deleted == False,
                         Task.tenant_id == tid))
        .where(User.tenant_id == tid, User.is_deleted == False, User.is_active == True)
        .group_by(User.id, User.full_name, User.designation, User.avatar_url)
        .order_by(func.sum(case((Task.status == TaskStatus.COMPLETED, 1), else_=0)).desc())
        .limit(5)
    )).all()

    performers = []
    for r in perf_rows:
        total = int(r.total_tasks or 0)
        done = int(r.completed or 0)
        pct = round(done / total * 100) if total > 0 else 0
        performers.append({
            "user_id": str(r.id),
            "full_name": r.full_name,
            "designation": r.designation or "—",
            "avatar_url": r.avatar_url,
            "total_tasks": total,
            "completed": done,
            "completion_pct": pct,
        })

    # Monthly performance line chart (completed tasks per month, last 6)
    monthly = []
    for i in range(5, -1, -1):
        target = now - timedelta(days=i * 30)
        m_start = target.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        m_end = now if i == 0 else (m_start + timedelta(days=32)).replace(day=1)

        done_cnt = (await db.execute(
            select(func.count(Task.id)).where(
                Task.tenant_id == tid, Task.is_deleted == False,
                Task.status == TaskStatus.COMPLETED,
                Task.completed_at >= m_start, Task.completed_at < m_end)
        )).scalar_one() or 0

        created_cnt = (await db.execute(
            select(func.count(Task.id)).where(
                Task.tenant_id == tid, Task.is_deleted == False,
                Task.created_at >= m_start, Task.created_at < m_end)
        )).scalar_one() or 0

        monthly.append({
            "month": m_start.strftime("%b"),
            "completed": int(done_cnt),
            "created": int(created_cnt),
        })

    return success_response({
        "top_performers": performers,
        "monthly_chart": monthly,
    }, "Productivity")


# ── 5. Recent Activities ──────────────────────────────────────────────────────
@router.get("/recent-activities")
async def recent_activities(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    type: str | None = None,   # filter: task | payment | client | document | compliance
    page: int = 1,
    page_size: int = 30,
):
    tid = _tid(tenant_id)
    limit = min(page_size, 100)
    offset = (page - 1) * limit

    # Fetch more rows when filtering to ensure we have enough after merge
    fetch_limit = limit + offset + 10

    activities = []

    if not type or type == "task":
        task_rows = (await db.execute(
            select(Task.id, Task.title, cast(Task.status, String).label("status"),
                   cast(Task.priority, String).label("priority"),
                   Task.created_at, Client.display_name.label("client_name"))
            .outerjoin(Client, Task.client_id == Client.id)
            .where(Task.tenant_id == tid, Task.is_deleted == False)
            .order_by(Task.created_at.desc()).limit(fetch_limit)
        )).all()
        for r in task_rows:
            activities.append({
                "type": "task", "id": str(r.id), "title": r.title,
                "subtitle": r.client_name or "—",
                "status": r.status.lower(), "priority": r.priority.lower(),
                "time": _ago(r.created_at), "created_at": r.created_at.isoformat(),
            })

    if not type or type == "payment":
        pay_rows = (await db.execute(
            select(Payment.id, Payment.amount, Payment.paid_at,
                   cast(Payment.status, String).label("status"),
                   Client.display_name.label("client_name"))
            .join(Client, Payment.client_id == Client.id)
            .where(Payment.tenant_id == tid)
            .order_by(Payment.paid_at.desc().nullslast()).limit(fetch_limit)
        )).all()
        for r in pay_rows:
            activities.append({
                "type": "payment", "id": str(r.id),
                "title": f"₹{float(r.amount):,.0f} received",
                "subtitle": r.client_name,
                "status": r.status.lower(),
                "time": _ago(r.paid_at), "created_at": r.paid_at.isoformat() if r.paid_at else "",
            })

    if not type or type == "client":
        client_rows = (await db.execute(
            select(Client.id, Client.display_name, cast(Client.status, String).label("status"),
                   Client.created_at)
            .where(Client.tenant_id == tid, Client.is_deleted == False)
            .order_by(Client.created_at.desc()).limit(fetch_limit)
        )).all()
        for r in client_rows:
            activities.append({
                "type": "client", "id": str(r.id),
                "title": r.display_name, "subtitle": "New client added",
                "status": r.status.lower(),
                "time": _ago(r.created_at), "created_at": r.created_at.isoformat(),
            })

    if not type or type == "compliance":
        from app.models.compliance import ComplianceCalendar
        comp_rows = (await db.execute(
            select(ComplianceCalendar.id, ComplianceCalendar.title,
                   cast(ComplianceCalendar.status, String).label("status"),
                   ComplianceCalendar.created_at)
            .where(ComplianceCalendar.tenant_id == tid, ComplianceCalendar.is_deleted == False)
            .order_by(ComplianceCalendar.created_at.desc()).limit(fetch_limit)
        )).all()
        for r in comp_rows:
            activities.append({
                "type": "compliance", "id": str(r.id),
                "title": r.title, "subtitle": "Compliance item",
                "status": r.status.lower(),
                "time": _ago(r.created_at), "created_at": r.created_at.isoformat(),
            })

    # Sort by created_at desc and paginate
    activities.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    total = len(activities)
    paginated = activities[offset:offset + limit]

    return success_response({"items": paginated, "total": total, "page": page, "page_size": limit}, "Recent activities")


# ── 6. Upcoming Tasks ─────────────────────────────────────────────────────────
@router.get("/upcoming-tasks")
async def upcoming_tasks(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    now = datetime.now(timezone.utc)
    tid = _tid(tenant_id)

    # Use date-only comparisons to avoid timezone/time mismatch with date columns
    today = now.date()
    tomorrow = today + timedelta(days=1)
    week_end = today + timedelta(days=7)

    def _task_row(r):
        return {
            "id": str(r.id), "title": r.title,
            "status": r.status.lower(), "priority": r.priority.lower(),
            "due_date": r.due_date.isoformat() if r.due_date else None,
            "client_name": r.client_name or "—",
            "assigned_to_name": r.assigned_name or "—",
        }

    base_cols = (
        Task.id, Task.title, cast(Task.status, String).label("status"),
        cast(Task.priority, String).label("priority"), Task.due_date,
        Client.display_name.label("client_name"),
        User.full_name.label("assigned_name"),
    )
    base_where = and_(
        Task.tenant_id == tid, Task.is_deleted == False,
        Task.status != TaskStatus.COMPLETED, Task.status != TaskStatus.CANCELLED,
    )

    # Today — cast due_date to date for comparison
    today_rows = (await db.execute(
        select(*base_cols)
        .outerjoin(Client, Task.client_id == Client.id)
        .outerjoin(User, Task.assigned_to == User.id)
        .where(base_where, func.date(Task.due_date) == today)
        .order_by(Task.priority.desc()).limit(20)
    )).all()

    # Upcoming (tomorrow → 7 days)
    upcoming_rows = (await db.execute(
        select(*base_cols)
        .outerjoin(Client, Task.client_id == Client.id)
        .outerjoin(User, Task.assigned_to == User.id)
        .where(base_where,
               func.date(Task.due_date) > today,
               func.date(Task.due_date) <= week_end)
        .order_by(Task.due_date.asc()).limit(20)
    )).all()

    # Overdue (due before today, not completed)
    overdue_rows = (await db.execute(
        select(*base_cols)
        .outerjoin(Client, Task.client_id == Client.id)
        .outerjoin(User, Task.assigned_to == User.id)
        .where(base_where,
               func.date(Task.due_date) < today,
               Task.due_date.isnot(None))
        .order_by(Task.due_date.asc()).limit(10)
    )).all()

    # Recently completed
    completed_rows = (await db.execute(
        select(*base_cols)
        .outerjoin(Client, Task.client_id == Client.id)
        .outerjoin(User, Task.assigned_to == User.id)
        .where(Task.tenant_id == tid, Task.is_deleted == False,
               Task.status == TaskStatus.COMPLETED)
        .order_by(Task.completed_at.desc().nullslast()).limit(10)
    )).all()

    return success_response({
        "today": [_task_row(r) for r in today_rows],
        "upcoming": [_task_row(r) for r in upcoming_rows],
        "overdue": [_task_row(r) for r in overdue_rows],
        "completed": [_task_row(r) for r in completed_rows],
    }, "Upcoming tasks")


# ── 7. Compliance Widget ──────────────────────────────────────────────────────
@router.get("/compliance-widget")
async def compliance_widget(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    days_ahead: int = 30,
):
    """
    Dedicated dashboard compliance widget.
    Returns upcoming + overdue compliance items grouped by urgency,
    plus a mini calendar of due dates for the current month.
    """
    from app.models.compliance import ComplianceCalendar, ComplianceStatus
    from sqlalchemy import select, cast, String

    now = datetime.now(timezone.utc)
    tid = _tid(tenant_id)
    window_end = now + timedelta(days=days_ahead)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_end = (month_start + timedelta(days=32)).replace(day=1)

    # Overdue items
    overdue_rows = (await db.execute(
        select(
            ComplianceCalendar.id,
            ComplianceCalendar.title,
            ComplianceCalendar.form_type,
            ComplianceCalendar.due_date,
            cast(ComplianceCalendar.status, String).label("status"),
            ComplianceCalendar.client_id,
        ).where(
            ComplianceCalendar.tenant_id == tid,
            ComplianceCalendar.is_deleted == False,
            ComplianceCalendar.due_date < now,
            ComplianceCalendar.status != ComplianceStatus.COMPLETED,
        ).order_by(ComplianceCalendar.due_date.asc()).limit(10)
    )).all()

    # Upcoming items (within window)
    upcoming_rows = (await db.execute(
        select(
            ComplianceCalendar.id,
            ComplianceCalendar.title,
            ComplianceCalendar.form_type,
            ComplianceCalendar.due_date,
            cast(ComplianceCalendar.status, String).label("status"),
            ComplianceCalendar.client_id,
        ).where(
            ComplianceCalendar.tenant_id == tid,
            ComplianceCalendar.is_deleted == False,
            ComplianceCalendar.due_date >= now,
            ComplianceCalendar.due_date <= window_end,
            ComplianceCalendar.status != ComplianceStatus.COMPLETED,
        ).order_by(ComplianceCalendar.due_date.asc()).limit(20)
    )).all()

    # Calendar dots: due dates in current month (for mini calendar rendering)
    month_rows = (await db.execute(
        select(ComplianceCalendar.due_date, ComplianceCalendar.title, ComplianceCalendar.form_type)
        .where(
            ComplianceCalendar.tenant_id == tid,
            ComplianceCalendar.is_deleted == False,
            ComplianceCalendar.due_date >= month_start,
            ComplianceCalendar.due_date < month_end,
        ).order_by(ComplianceCalendar.due_date.asc())
    )).all()

    def _days_until(dt) -> int:
        return max(0, (dt.replace(tzinfo=timezone.utc) - now).days) if dt else 0

    def _urgency(dt) -> str:
        d = _days_until(dt)
        if d == 0: return "today"
        if d <= 3: return "critical"
        if d <= 7: return "high"
        if d <= 14: return "medium"
        return "low"

    def _fmt_item(r) -> dict:
        return {
            "id": str(r.id),
            "title": r.title,
            "form_type": r.form_type,
            "due_date": r.due_date.isoformat() if r.due_date else None,
            "status": r.status,
            "client_id": str(r.client_id) if r.client_id else None,
            "days_until": _days_until(r.due_date),
            "urgency": _urgency(r.due_date),
        }

    # Group calendar dots by day-of-month
    calendar_dots: dict[int, list] = {}
    for r in month_rows:
        day = r.due_date.day
        calendar_dots.setdefault(day, []).append(r.form_type or r.title)

    return success_response({
        "overdue": [_fmt_item(r) for r in overdue_rows],
        "upcoming": [_fmt_item(r) for r in upcoming_rows],
        "counts": {
            "overdue": len(overdue_rows),
            "urgent": sum(1 for r in upcoming_rows if _days_until(r.due_date) <= 3),
            "due_today": sum(1 for r in upcoming_rows if _days_until(r.due_date) == 0),
            "due_this_week": sum(1 for r in upcoming_rows if _days_until(r.due_date) <= 7),
            "upcoming": len(upcoming_rows),
        },
        "calendar_dots": calendar_dots,
        "month": now.strftime("%B %Y"),
    }, "Compliance widget")


# ── 8. Best Performers Leaderboard (Practive parity) ─────────────────────────
@router.get("/leaderboard")
async def leaderboard(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    limit: int = 10,
):
    """
    Employee leaderboard — name, total tasks assigned, completed, completion %.
    Matches Practive's 'Best Performer' dashboard widget.
    """
    from sqlalchemy import case as sa_case
    tid = _tid(tenant_id)

    rows = (await db.execute(
        select(
            User.id,
            User.full_name,
            User.designation,
            User.avatar_url,
            func.count(Task.id).label("total"),
            func.sum(sa_case((Task.status == TaskStatus.COMPLETED, 1), else_=0)).label("completed"),
        )
        .join(Task, (Task.assigned_to == User.id) & (Task.is_deleted == False) & (Task.tenant_id == tid))
        .where(User.tenant_id == tid, User.is_deleted == False, User.is_active == True)
        .group_by(User.id, User.full_name, User.designation, User.avatar_url)
        .order_by(func.sum(sa_case((Task.status == TaskStatus.COMPLETED, 1), else_=0)).desc())
        .limit(limit)
    )).all()

    board = []
    for rank, r in enumerate(rows, start=1):
        total = int(r.total or 0)
        done = int(r.completed or 0)
        board.append({
            "rank": rank,
            "user_id": str(r.id),
            "full_name": r.full_name,
            "designation": r.designation or "—",
            "avatar_url": r.avatar_url,
            "total_tasks": total,
            "completed": done,
            "completion_pct": round(done / total * 100) if total else 0,
        })

    return success_response({"leaderboard": board}, "Best performers leaderboard")


# ── 9. Compliance Filing Type Counters (Practive parity) ─────────────────────
@router.get("/filing-counters")
async def filing_counters(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """
    Per-filing-type task/compliance counts for the dashboard.
    Matches Practive's GSTR-1 / GSTR-3B / ITR / Audit / TDS counters.
    """
    from app.models.compliance import ComplianceCalendar, ComplianceStatus
    from sqlalchemy import cast, String as SAString, case as sa_case

    tid = _tid(tenant_id)

    rows = (await db.execute(
        select(
            ComplianceCalendar.form_type,
            func.count(ComplianceCalendar.id).label("total"),
            func.sum(sa_case((ComplianceCalendar.status == ComplianceStatus.COMPLETED, 1), else_=0)).label("completed"),
        )
        .where(
            ComplianceCalendar.tenant_id == tid,
            ComplianceCalendar.is_deleted == False,
            ComplianceCalendar.form_type.isnot(None),
        )
        .group_by(ComplianceCalendar.form_type)
        .order_by(func.count(ComplianceCalendar.id).desc())
    )).all()

    counters = [
        {
            "form_type": r.form_type,
            "total": int(r.total or 0),
            "completed": int(r.completed or 0) if r.completed else 0,
            "pending": int(r.total or 0) - (int(r.completed or 0) if r.completed else 0),
        }
        for r in rows
    ]

    return success_response({"counters": counters}, "Filing type counters")


# ── 10. Indian Holidays Widget (Practive parity) ──────────────────────────────
@router.get("/holidays")
async def holidays_widget(
    current_user: StaffOrAbove,
    year: int = 0,
):
    """
    Upcoming Indian public holidays for the dashboard calendar widget.
    Matches Practive's 'Upcoming Holidays' dashboard section.
    """
    from datetime import datetime, timezone
    from app.api.v1.endpoints.industry_config import INDIAN_HOLIDAYS_2026

    now = datetime.now(timezone.utc)
    target_year = year or now.year

    upcoming = []
    for name, date_str in INDIAN_HOLIDAYS_2026:
        adjusted_date = date_str.replace("2026", str(target_year))
        try:
            dt = datetime.strptime(adjusted_date, "%Y-%m-%d")
            if dt.date() >= now.date():
                days_away = (dt.date() - now.date()).days
                upcoming.append({
                    "name": name,
                    "date": adjusted_date,
                    "days_away": days_away,
                    "is_today": days_away == 0,
                    "is_this_week": days_away <= 7,
                })
        except ValueError:
            continue

    upcoming.sort(key=lambda x: x["date"])
    return success_response(
        {"year": target_year, "upcoming": upcoming[:10], "total": len(upcoming)},
        "Upcoming holidays"
    )
