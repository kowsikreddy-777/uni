from datetime import datetime, timezone, timedelta
from sqlalchemy import select, func, and_, text, case as sa_case
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.billing import Invoice, Payment
from app.models.task import Task, TaskStatus
from app.models.timesheet import TimeEntry, AttendanceRecord
from app.models.compliance import ComplianceCalendar, ComplianceStatus
from app.db.redis import RedisCache

cache = RedisCache(prefix="reports")


def _parse_dates(date_from: str, date_to: str):
    """Parse ISO date strings to UTC datetimes."""
    try:
        d_from = datetime.fromisoformat(date_from).replace(tzinfo=timezone.utc)
        d_to = datetime.fromisoformat(date_to).replace(tzinfo=timezone.utc)
    except ValueError:
        d_from = datetime.strptime(date_from, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        d_to = datetime.strptime(date_to, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return d_from, d_to


def _range_dates(range_str: str | None, date_from: str | None, date_to: str | None):
    """Resolve date range from ?range= shorthand or explicit dates."""
    now = datetime.now(timezone.utc)
    if range_str == "last_week":
        d_to = now
        d_from = now - timedelta(days=7)
    elif range_str == "last_month":
        d_to = now
        d_from = now - timedelta(days=30)
    elif range_str == "last_quarter":
        d_to = now
        d_from = now - timedelta(days=90)
    elif range_str == "last_year":
        d_to = now
        d_from = now - timedelta(days=365)
    elif date_from and date_to:
        d_from, d_to = _parse_dates(date_from, date_to)
    else:
        # default: last 6 months
        d_to = now
        d_from = now - timedelta(days=180)
    return d_from, d_to


class ReportsService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ── Summary ───────────────────────────────────────────────────────────────

    async def summary(self, tenant_id: str, d_from: datetime, d_to: datetime) -> dict:
        # Revenue collected in period
        rev_stmt = select(func.sum(Invoice.paid_amount)).where(
            Invoice.tenant_id == tenant_id,
            Invoice.issue_date.between(d_from, d_to),
            Invoice.is_deleted == False,
        )
        revenue = float((await self.db.execute(rev_stmt)).scalar_one() or 0)

        # Task completion rate
        task_stmt = select(
            func.count(Task.id).label("total"),
            func.sum(sa_case((Task.status == TaskStatus.COMPLETED, 1), else_=0)).label("completed"),
        ).where(Task.tenant_id == tenant_id, Task.is_deleted == False)
        tr = (await self.db.execute(task_stmt)).one()
        task_total = tr.total or 0
        task_completed = int(tr.completed or 0)
        task_completion_pct = round(task_completed / task_total * 100, 1) if task_total else 0

        # Billable hours
        bh_stmt = select(
            func.sum(sa_case((TimeEntry.is_billable == True, TimeEntry.duration_minutes), else_=0)).label("billable"),
            func.sum(TimeEntry.duration_minutes).label("total"),
        ).where(
            TimeEntry.tenant_id == tenant_id,
            TimeEntry.started_at.between(d_from, d_to),
            TimeEntry.is_deleted == False,
        )
        bhr = (await self.db.execute(bh_stmt)).one()
        billable_hours = round((bhr.billable or 0) / 60, 1)
        total_hours = round((bhr.total or 0) / 60, 1)
        billable_pct = round(billable_hours / total_hours * 100, 1) if total_hours else 0

        # Compliance rate
        comp_stmt = select(
            func.count(ComplianceCalendar.id).label("total"),
            func.sum(sa_case((ComplianceCalendar.status == ComplianceStatus.COMPLETED, 1), else_=0)).label("completed"),
        ).where(ComplianceCalendar.tenant_id == tenant_id, ComplianceCalendar.is_deleted == False)
        cr = (await self.db.execute(comp_stmt)).one()
        comp_total = cr.total or 0
        comp_completed = int(cr.completed or 0)
        compliance_rate = round(comp_completed / comp_total * 100, 1) if comp_total else 0

        return {
            "revenue": revenue,
            "task_completion": task_completion_pct,
            "task_completed": task_completed,
            "task_total": task_total,
            "billable_hours": billable_hours,
            "billable_pct": billable_pct,
            "compliance_rate": compliance_rate,
            "compliance_completed": comp_completed,
            "compliance_total": comp_total,
        }

    # ── Revenue ───────────────────────────────────────────────────────────────

    async def revenue_report(self, tenant_id: str, d_from: datetime, d_to: datetime) -> dict:
        # Monthly breakdown via subquery (avoids PostgreSQL GROUP BY parameterization issue)
        inner = select(
            func.date_trunc(text("'month'"), Invoice.issue_date).label("month"),
            Invoice.paid_amount.label("paid"),
            Invoice.total_amount.label("total"),
        ).where(
            Invoice.tenant_id == tenant_id,
            Invoice.is_deleted == False,
            Invoice.issue_date >= d_from,
            Invoice.issue_date <= d_to,
        ).subquery()

        monthly_stmt = select(
            inner.c.month,
            func.sum(inner.c.paid).label("revenue"),
            func.sum(inner.c.total).label("invoiced"),
        ).group_by(inner.c.month).order_by(inner.c.month)

        monthly_rows = (await self.db.execute(monthly_stmt)).all()
        monthly = [
            {
                "month": row.month.strftime("%b %Y") if row.month else "",
                "revenue": float(row.revenue or 0),
                "invoiced": float(row.invoiced or 0),
            }
            for row in monthly_rows
        ]

        # Totals
        totals_stmt = select(
            func.sum(Invoice.total_amount).label("total_invoiced"),
            func.sum(Invoice.paid_amount).label("total_collected"),
            func.count(Invoice.id).label("invoice_count"),
        ).where(
            Invoice.tenant_id == tenant_id,
            Invoice.is_deleted == False,
            Invoice.issue_date >= d_from,
            Invoice.issue_date <= d_to,
        )
        r = (await self.db.execute(totals_stmt)).one()
        return {
            "total_invoiced": float(r.total_invoiced or 0),
            "total_collected": float(r.total_collected or 0),
            "outstanding": float((r.total_invoiced or 0) - (r.total_collected or 0)),
            "invoice_count": r.invoice_count,
            "monthly": monthly,
        }

    # ── Task summary ──────────────────────────────────────────────────────────

    async def task_summary(self, tenant_id: str) -> dict:
        stmt = select(Task.status, func.count(Task.id).label("count")).where(
            Task.tenant_id == tenant_id, Task.is_deleted == False
        ).group_by(Task.status)
        rows = (await self.db.execute(stmt)).all()
        # Normalize to lowercase for frontend compatibility
        by_status: dict = {
            (row.status.lower() if isinstance(row.status, str) else row.status.value.lower()): row.count
            for row in rows
        }
        total = sum(by_status.values())
        return {"total": total, **by_status}

    # ── Team productivity ─────────────────────────────────────────────────────

    async def team_productivity(self, tenant_id: str, d_from: datetime, d_to: datetime) -> list:
        from app.models.user import User
        stmt = (
            select(
                User.id,
                User.full_name,
                func.count(Task.id).label("total_tasks"),
                func.sum(sa_case((Task.status == TaskStatus.COMPLETED, 1), else_=0)).label("completed_tasks"),
            )
            .outerjoin(Task, and_(
                Task.assigned_to == User.id,
                Task.tenant_id == tenant_id,
                Task.is_deleted == False,
            ))
            .where(User.tenant_id == tenant_id, User.is_deleted == False, User.is_active == True)
            .group_by(User.id, User.full_name)
            .order_by(func.sum(sa_case((Task.status == TaskStatus.COMPLETED, 1), else_=0)).desc())
        )
        rows = (await self.db.execute(stmt)).all()
        return [
            {
                "user_id": str(r.id),
                "full_name": r.full_name,
                "total_tasks": r.total_tasks or 0,
                "completed_tasks": int(r.completed_tasks or 0),
            }
            for r in rows
        ]

    # ── Client profitability ──────────────────────────────────────────────────

    async def client_profitability(self, tenant_id: str) -> list:
        from app.models.client import Client
        stmt = select(
            Invoice.client_id,
            func.sum(Invoice.total_amount).label("invoiced"),
            func.sum(Invoice.paid_amount).label("collected"),
        ).where(
            Invoice.tenant_id == tenant_id,
            Invoice.is_deleted == False,
        ).group_by(Invoice.client_id)
        rows = (await self.db.execute(stmt)).all()

        if rows:
            client_ids = [r.client_id for r in rows]
            cn_stmt = select(Client.id, Client.display_name).where(
                Client.id.in_(client_ids),
                Client.tenant_id == tenant_id,
                Client.is_deleted == False,
            )
            cn_rows = (await self.db.execute(cn_stmt)).all()
            client_names = {str(r.id): r.display_name for r in cn_rows}
        else:
            client_names = {}

        return [
            {
                "client_id": str(r.client_id),
                "client_name": client_names.get(str(r.client_id), "Unknown"),
                "revenue": float(r.collected or 0),
                "invoiced": float(r.invoiced or 0),
                "outstanding": float((r.invoiced or 0) - (r.collected or 0)),
            }
            for r in rows
        ]

    # ── Billable hours ────────────────────────────────────────────────────────

    async def billable_hours(self, tenant_id: str, d_from: datetime, d_to: datetime) -> dict:
        stmt = select(
            func.sum(sa_case((TimeEntry.is_billable == True, TimeEntry.duration_minutes), else_=0)).label("billable_min"),
            func.sum(sa_case((TimeEntry.is_billable == False, TimeEntry.duration_minutes), else_=0)).label("non_billable_min"),
            func.sum(TimeEntry.duration_minutes).label("total_min"),
            func.count(TimeEntry.id).label("entry_count"),
        ).where(
            TimeEntry.tenant_id == tenant_id,
            TimeEntry.started_at.between(d_from, d_to),
            TimeEntry.is_deleted == False,
        )
        r = (await self.db.execute(stmt)).one()
        billable_h = round((r.billable_min or 0) / 60, 1)
        non_billable_h = round((r.non_billable_min or 0) / 60, 1)
        total_h = round((r.total_min or 0) / 60, 1)
        return {
            "billable_hours": billable_h,
            "non_billable_hours": non_billable_h,
            "total_hours": total_h,
            "billable_percentage": round(billable_h / total_h * 100, 1) if total_h else 0,
            "entry_count": r.entry_count,
        }

    # ── Compliance summary ────────────────────────────────────────────────────

    async def compliance_summary(self, tenant_id: str) -> dict:
        stmt = select(
            func.count(ComplianceCalendar.id).label("total"),
            func.sum(sa_case((ComplianceCalendar.status == ComplianceStatus.COMPLETED, 1), else_=0)).label("completed"),
            func.sum(sa_case((ComplianceCalendar.status == ComplianceStatus.OVERDUE, 1), else_=0)).label("overdue"),
            func.sum(sa_case((ComplianceCalendar.status == ComplianceStatus.UPCOMING, 1), else_=0)).label("upcoming"),
        ).where(
            ComplianceCalendar.tenant_id == tenant_id,
            ComplianceCalendar.is_deleted == False,
        )
        r = (await self.db.execute(stmt)).one()
        total = r.total or 1
        return {
            "total": r.total or 0,
            "completed": int(r.completed or 0),
            "overdue": int(r.overdue or 0),
            "upcoming": int(r.upcoming or 0),
            "completion_rate": round(int(r.completed or 0) / total * 100, 1),
        }

    # ── Financial summary ─────────────────────────────────────────────────────

    async def financial_summary(self, tenant_id: str, d_from: datetime, d_to: datetime) -> dict:
        from app.models.billing import InvoiceStatus, Expense, PaymentStatus

        inv_stmt = select(func.sum(Invoice.total_amount)).where(
            Invoice.tenant_id == tenant_id,
            Invoice.issue_date.between(d_from, d_to),
            Invoice.is_deleted == False,
        )
        total_invoiced = float((await self.db.execute(inv_stmt)).scalar_one() or 0)

        pay_stmt = select(func.sum(Payment.amount)).where(
            Payment.tenant_id == tenant_id,
            Payment.paid_at.between(d_from, d_to),
            Payment.status == PaymentStatus.SUCCESS,
            Payment.is_deleted == False,
        )
        total_collected = float((await self.db.execute(pay_stmt)).scalar_one() or 0)

        exp_stmt = select(func.sum(Expense.amount)).where(
            Expense.tenant_id == tenant_id,
            Expense.expense_date.between(d_from, d_to),
            Expense.is_deleted == False,
        )
        total_expenses = float((await self.db.execute(exp_stmt)).scalar_one() or 0)

        out_stmt = select(func.sum(Invoice.total_amount - Invoice.paid_amount)).where(
            Invoice.tenant_id == tenant_id,
            Invoice.status.in_([InvoiceStatus.SENT, InvoiceStatus.OVERDUE, InvoiceStatus.PARTIALLY_PAID]),
            Invoice.is_deleted == False,
        )
        outstanding = float((await self.db.execute(out_stmt)).scalar_one() or 0)

        return {
            "total_invoiced": total_invoiced,
            "total_collected": total_collected,
            "total_expenses": total_expenses,
            "net_profit": total_collected - total_expenses,
            "outstanding_receivables": outstanding,
            "total_outstanding": outstanding,
            "total_overdue": outstanding,   # proxy — overdue is subset of outstanding
            "collection_rate": round(total_collected / total_invoiced * 100, 1) if total_invoiced else 0,
        }
