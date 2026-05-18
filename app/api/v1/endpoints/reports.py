from typing import Annotated, Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.services.reports import ReportsService, _range_dates
from app.utils.response import success_response

router = APIRouter()
AdminOrAbove = Annotated[User, Depends(has_role(Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]


def _dates(
    range: Optional[str] = Query(None, description="last_week | last_month | last_quarter | last_year"),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
):
    return _range_dates(range, date_from, date_to)


# ── Summary (all KPIs in one call) ───────────────────────────────────────────

@router.get("/summary")
async def reports_summary(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    range: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
):
    d_from, d_to = _range_dates(range, date_from, date_to)
    svc = ReportsService(db)
    data = await svc.summary(tenant_id=tenant_id, d_from=d_from, d_to=d_to)
    return success_response(data)


# ── Revenue ───────────────────────────────────────────────────────────────────

@router.get("/revenue")
async def revenue_report(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    range: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
):
    d_from, d_to = _range_dates(range, date_from, date_to)
    svc = ReportsService(db)
    data = await svc.revenue_report(tenant_id=tenant_id, d_from=d_from, d_to=d_to)
    return success_response(data)


# ── Tasks ─────────────────────────────────────────────────────────────────────

@router.get("/tasks/summary")
async def task_summary(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    svc = ReportsService(db)
    data = await svc.task_summary(tenant_id=tenant_id)
    return success_response(data)


# ── Team productivity ─────────────────────────────────────────────────────────

@router.get("/team/productivity")
async def team_productivity(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    range: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
):
    d_from, d_to = _range_dates(range, date_from, date_to)
    svc = ReportsService(db)
    data = await svc.team_productivity(tenant_id=tenant_id, d_from=d_from, d_to=d_to)
    return success_response(data)


# ── Client profitability ──────────────────────────────────────────────────────

@router.get("/clients/profitability")
async def client_profitability(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    svc = ReportsService(db)
    data = await svc.client_profitability(tenant_id=tenant_id)
    return success_response(data)


# ── Billable hours ────────────────────────────────────────────────────────────

@router.get("/timesheets/billable")
async def billable_hours_report(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    range: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
):
    d_from, d_to = _range_dates(range, date_from, date_to)
    svc = ReportsService(db)
    data = await svc.billable_hours(tenant_id=tenant_id, d_from=d_from, d_to=d_to)
    return success_response(data)


# ── Compliance summary ────────────────────────────────────────────────────────

@router.get("/compliance/summary")
async def compliance_summary_report(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    svc = ReportsService(db)
    data = await svc.compliance_summary(tenant_id=tenant_id)
    return success_response(data)


# ── Financial summary ─────────────────────────────────────────────────────────

@router.get("/financial-summary")
async def financial_summary(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    range: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
):
    d_from, d_to = _range_dates(range, date_from, date_to)
    svc = ReportsService(db)
    data = await svc.financial_summary(tenant_id=tenant_id, d_from=d_from, d_to=d_to)
    return success_response(data)


# ── Attendance overtime ───────────────────────────────────────────────────────

@router.get("/attendance/overtime")
async def overtime_report(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    range: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
):
    from sqlalchemy import select, func
    from app.models.timesheet import AttendanceRecord
    from app.models.user import User

    d_from, d_to = _range_dates(range, date_from, date_to)
    date_from_str = d_from.strftime("%Y-%m-%d")
    date_to_str = d_to.strftime("%Y-%m-%d")

    stmt = (
        select(
            User.id,
            User.full_name,
            User.email,
            func.sum(AttendanceRecord.overtime_hours).label("total_overtime"),
            func.count(AttendanceRecord.id).label("days_worked"),
        )
        .join(AttendanceRecord, AttendanceRecord.user_id == User.id)
        .where(
            AttendanceRecord.tenant_id == tenant_id,
            AttendanceRecord.date >= date_from_str,
            AttendanceRecord.date <= date_to_str,
            AttendanceRecord.is_deleted == False,
            User.is_deleted == False,
        )
        .group_by(User.id, User.full_name, User.email)
        .order_by(func.sum(AttendanceRecord.overtime_hours).desc())
    )
    rows = (await db.execute(stmt)).all()
    return success_response({
        "employees": [
            {
                "user_id": str(r.id),
                "full_name": r.full_name,
                "email": r.email,
                "total_overtime_hours": float(r.total_overtime or 0),
                "days_worked": r.days_worked,
            }
            for r in rows
        ],
    })


# ── Consulting profitability ──────────────────────────────────────────────────

@router.get("/consulting/profitability")
async def consulting_profitability_report(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    range: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
):
    from sqlalchemy import select, func
    from app.models.billing import Invoice, Expense
    from app.models.timesheet import TimeEntry
    from app.models.client import Client

    d_from, d_to = _range_dates(range, date_from, date_to)

    rev_stmt = (
        select(Invoice.client_id, func.sum(Invoice.paid_amount).label("revenue"))
        .where(Invoice.tenant_id == tenant_id, Invoice.issue_date.between(d_from, d_to), Invoice.is_deleted == False)
        .group_by(Invoice.client_id)
    )
    revenue_map = {str(r.client_id): float(r.revenue or 0) for r in (await db.execute(rev_stmt)).all()}

    exp_stmt = (
        select(Expense.client_id, func.sum(Expense.amount).label("expenses"))
        .where(Expense.tenant_id == tenant_id, Expense.expense_date.between(d_from, d_to), Expense.is_deleted == False)
        .group_by(Expense.client_id)
    )
    expense_map = {str(r.client_id): float(r.expenses or 0) for r in (await db.execute(exp_stmt)).all()}

    hours_stmt = (
        select(TimeEntry.client_id, func.sum(TimeEntry.duration_minutes).label("minutes"))
        .where(TimeEntry.tenant_id == tenant_id, TimeEntry.started_at.between(d_from, d_to),
               TimeEntry.is_billable == True, TimeEntry.is_deleted == False)
        .group_by(TimeEntry.client_id)
    )
    hours_map = {str(r.client_id): round((r.minutes or 0) / 60, 2) for r in (await db.execute(hours_stmt)).all()}

    all_ids = set(revenue_map) | set(expense_map) | set(hours_map)
    cn_stmt = select(Client.id, Client.display_name).where(
        Client.tenant_id == tenant_id, Client.is_deleted == False,
    )
    client_names = {str(r.id): r.display_name for r in (await db.execute(cn_stmt)).all()}

    results = []
    for cid in all_ids:
        rev = revenue_map.get(cid, 0)
        exp = expense_map.get(cid, 0)
        hrs = hours_map.get(cid, 0)
        profit = rev - exp
        results.append({
            "client_id": cid,
            "client_name": client_names.get(cid, "Unknown"),
            "revenue": rev,
            "expenses": exp,
            "gross_profit": profit,
            "profit_margin_pct": round(profit / rev * 100, 1) if rev else 0,
            "billable_hours": hrs,
            "revenue_per_hour": round(rev / hrs, 2) if hrs else 0,
        })
    results.sort(key=lambda x: x["gross_profit"], reverse=True)

    return success_response({
        "clients": results,
        "totals": {
            "revenue": round(sum(r["revenue"] for r in results), 2),
            "expenses": round(sum(r["expenses"] for r in results), 2),
            "gross_profit": round(sum(r["gross_profit"] for r in results), 2),
            "billable_hours": round(sum(r["billable_hours"] for r in results), 2),
        },
    })


# ── Excel Export ──────────────────────────────────────────────────────────────

def _build_xlsx(headers: list, rows: list[list]) -> bytes:
    """Build an xlsx file in-memory using openpyxl."""
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        wb = openpyxl.Workbook()
        ws = wb.active
        # Header row
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="2563EB")
            cell.alignment = Alignment(horizontal="center")
        for row in rows:
            ws.append(row)
        import io
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
    except ImportError:
        # Fallback: CSV bytes
        import io, csv
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(headers)
        w.writerows(rows)
        return buf.getvalue().encode()


@router.get("/export/revenue")
async def export_revenue(
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
    range: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    format: str = Query("xlsx"),
):
    """Export revenue report as Excel or CSV."""
    d_from, d_to = _range_dates(range, date_from, date_to)
    svc = ReportsService(db)
    data = await svc.revenue_report(tenant_id=tenant_id, d_from=d_from, d_to=d_to)
    monthly = data.get("monthly", [])
    headers = ["Month", "Revenue (Collected)", "Invoiced"]
    rows = [[r.get("month"), r.get("revenue", 0), r.get("invoiced", 0)] for r in monthly]
    content = _build_xlsx(headers, rows)
    media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if format == "xlsx" else "text/csv"
    ext = "xlsx" if format == "xlsx" else "csv"
    return StreamingResponse(
        iter([content]),
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename=revenue-report.{ext}"},
    )


@router.get("/export/tasks")
async def export_tasks(
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
    format: str = Query("xlsx"),
):
    """Export task summary as Excel."""
    svc = ReportsService(db)
    data = await svc.task_summary(tenant_id=tenant_id)
    headers = ["Status", "Count"]
    rows = [[k, v] for k, v in data.items() if isinstance(v, (int, float))]
    content = _build_xlsx(headers, rows)
    media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if format == "xlsx" else "text/csv"
    ext = "xlsx" if format == "xlsx" else "csv"
    return StreamingResponse(
        iter([content]),
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename=task-summary.{ext}"},
    )


@router.get("/export/team-productivity")
async def export_team_productivity(
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
    range: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    format: str = Query("xlsx"),
):
    """Export team productivity as Excel."""
    d_from, d_to = _range_dates(range, date_from, date_to)
    svc = ReportsService(db)
    data = await svc.team_productivity(tenant_id=tenant_id, d_from=d_from, d_to=d_to)
    members = data if isinstance(data, list) else []
    headers = ["Employee", "Total Tasks", "Completed", "Completion %"]
    rows = [[m.get("full_name"), m.get("total_tasks", 0), m.get("completed_tasks", 0), m.get("completion_pct", 0)] for m in members]
    content = _build_xlsx(headers, rows)
    media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if format == "xlsx" else "text/csv"
    ext = "xlsx" if format == "xlsx" else "csv"
    return StreamingResponse(
        iter([content]),
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename=team-productivity.{ext}"},
    )


@router.get("/export/client-profitability")
async def export_client_profitability(
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
    format: str = Query("xlsx"),
):
    """Export client profitability as Excel."""
    svc = ReportsService(db)
    data = await svc.client_profitability(tenant_id=tenant_id)
    clients = data if isinstance(data, list) else []
    headers = ["Client", "Revenue", "Outstanding", "Profit"]
    rows = [[c.get("client_name"), c.get("revenue", 0), c.get("outstanding", 0), c.get("gross_profit", 0)] for c in clients]
    content = _build_xlsx(headers, rows)
    media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if format == "xlsx" else "text/csv"
    ext = "xlsx" if format == "xlsx" else "csv"
    return StreamingResponse(
        iter([content]),
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename=client-profitability.{ext}"},
    )


@router.get("/export/financial-summary")
async def export_financial_summary(
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
    range: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    format: str = Query("xlsx"),
):
    """Export financial summary as Excel."""
    d_from, d_to = _range_dates(range, date_from, date_to)
    svc = ReportsService(db)
    data = await svc.financial_summary(tenant_id=tenant_id, d_from=d_from, d_to=d_to)
    headers = ["Metric", "Value (₹)"]
    rows = [
        ["Total Invoiced", data.get("total_invoiced", 0)],
        ["Total Collected", data.get("total_collected", 0)],
        ["Outstanding", data.get("total_outstanding", 0)],
        ["Overdue", data.get("total_overdue", 0)],
        ["Total Expenses", data.get("total_expenses", 0)],
        ["Net Revenue", (data.get("total_collected", 0) or 0) - (data.get("total_expenses", 0) or 0)],
    ]
    content = _build_xlsx(headers, rows)
    media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if format == "xlsx" else "text/csv"
    ext = "xlsx" if format == "xlsx" else "csv"
    return StreamingResponse(
        iter([content]),
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename=financial-summary.{ext}"},
    )


@router.get("/export/attendance/overtime")
async def export_overtime(
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
    range: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    format: str = Query("xlsx"),
):
    """Export attendance overtime report as Excel or CSV."""
    from sqlalchemy import select, func
    from app.models.timesheet import AttendanceRecord
    from app.models.user import User

    d_from, d_to = _range_dates(range, date_from, date_to)
    stmt = (
        select(
            User.full_name,
            User.email,
            func.sum(AttendanceRecord.overtime_hours).label("total_overtime"),
            func.count(AttendanceRecord.id).label("days_worked"),
        )
        .join(AttendanceRecord, AttendanceRecord.user_id == User.id)
        .where(
            AttendanceRecord.tenant_id == tenant_id,
            AttendanceRecord.date >= d_from.strftime("%Y-%m-%d"),
            AttendanceRecord.date <= d_to.strftime("%Y-%m-%d"),
            AttendanceRecord.is_deleted == False,
            User.is_deleted == False,
        )
        .group_by(User.full_name, User.email)
        .order_by(func.sum(AttendanceRecord.overtime_hours).desc())
    )
    rows_data = (await db.execute(stmt)).all()
    headers = ["Employee", "Email", "Total Overtime Hours", "Days Worked"]
    rows = [[r.full_name, r.email, float(r.total_overtime or 0), r.days_worked] for r in rows_data]
    content = _build_xlsx(headers, rows)
    media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if format == "xlsx" else "text/csv"
    ext = "xlsx" if format == "xlsx" else "csv"
    return StreamingResponse(
        iter([content]),
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename=overtime-report.{ext}"},
    )


# ── Unbilled Tasks Report ─────────────────────────────────────────────────────

@router.get("/unbilled-tasks")
async def unbilled_tasks_report(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    client_id: Optional[str] = Query(None),
    assigned_to: Optional[str] = Query(None),
):
    """List completed tasks that have not yet been invoiced (is_unbilled=True)."""
    from sqlalchemy import select
    from app.models.task import Task, TaskStatus
    from app.models.client import Client
    from app.models.user import User
    import uuid as _uuid

    stmt = (
        select(Task)
        .where(
            Task.tenant_id == tenant_id,
            Task.is_deleted == False,
            Task.is_unbilled == True,
            Task.status == TaskStatus.COMPLETED,
        )
        .order_by(Task.completed_at.desc().nullslast())
    )
    if client_id:
        stmt = stmt.where(Task.client_id == _uuid.UUID(client_id))
    if assigned_to:
        stmt = stmt.where(Task.assigned_to == _uuid.UUID(assigned_to))

    tasks = (await db.execute(stmt)).scalars().all()

    client_ids = {t.client_id for t in tasks if t.client_id}
    user_ids = {t.assigned_to for t in tasks if t.assigned_to}
    clients_map: dict = {}
    users_map: dict = {}
    if client_ids:
        rows = (await db.execute(select(Client.id, Client.display_name).where(Client.id.in_(client_ids)))).all()
        clients_map = {str(r.id): r.display_name for r in rows}
    if user_ids:
        rows = (await db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))).all()
        users_map = {str(r.id): r.full_name for r in rows}

    return success_response({
        "total": len(tasks),
        "items": [
            {
                "id": str(t.id),
                "title": t.title,
                "client_id": str(t.client_id) if t.client_id else None,
                "client_name": clients_map.get(str(t.client_id)) if t.client_id else None,
                "assigned_to": str(t.assigned_to) if t.assigned_to else None,
                "assignee_name": users_map.get(str(t.assigned_to)) if t.assigned_to else None,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
                "estimated_hours": t.estimated_hours,
                "tags": t.tags,
            }
            for t in tasks
        ],
    })


# ── DSC Expiry Report ─────────────────────────────────────────────────────────

@router.get("/dsc-expiry")
async def dsc_expiry_report(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    days: int = Query(90, description="Alert window in days (default 90)"),
):
    """List DSC certificates expiring within the given number of days."""
    from sqlalchemy import select
    from datetime import datetime, timezone, timedelta
    from app.models.document import DSCRecord

    now = datetime.now(timezone.utc)
    cutoff = now + timedelta(days=days)
    stmt = (
        select(DSCRecord)
        .where(
            DSCRecord.tenant_id == tenant_id,
            DSCRecord.is_deleted == False,
            DSCRecord.expiry_date <= cutoff,
        )
        .order_by(DSCRecord.expiry_date.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return success_response({
        "expiring": [
            {
                "id": str(r.id),
                "holder_name": r.holder_name,
                "din_or_pan": r.din_or_pan,
                "client_id": str(r.client_id) if r.client_id else None,
                "expiry_date": r.expiry_date.isoformat() if r.expiry_date else None,
                "days_remaining": (r.expiry_date - now).days if r.expiry_date else None,
                "is_expired": r.expiry_date < now if r.expiry_date else False,
                "dsc_class": r.dsc_class,
                "is_active": r.is_active,
            }
            for r in rows
        ],
        "total": len(rows),
        "alert_window_days": days,
    })
