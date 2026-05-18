from uuid import UUID
from datetime import datetime, timezone, date, timedelta
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.timesheet import AttendanceRecord
from app.schemas.attendance import AttendanceResponse, ClockInRequest, LeaveRequest
from app.core.exceptions import NotFoundError, BadRequestError


class AttendanceService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ── helpers ──────────────────────────────────────────────────────────────

    async def _get_today_record(self, tenant_id: str, user_id: UUID) -> AttendanceRecord | None:
        today = date.today().isoformat()
        stmt = (
            select(AttendanceRecord)
            .where(
                AttendanceRecord.tenant_id == tenant_id,
                AttendanceRecord.user_id == user_id,
                AttendanceRecord.date == today,
                AttendanceRecord.is_leave == False,
                AttendanceRecord.is_deleted == False,
            )
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    # ── clock in ─────────────────────────────────────────────────────────────

    async def clock_in(self, tenant_id: str, user_id: UUID, payload: ClockInRequest) -> AttendanceResponse:
        existing = await self._get_today_record(tenant_id, user_id)
        if existing:
            raise BadRequestError("Already clocked in today")

        record = AttendanceRecord(
            tenant_id=tenant_id,
            user_id=user_id,
            date=date.today().isoformat(),
            clock_in=datetime.now(timezone.utc),
            work_mode=payload.work_mode,
            is_leave=False,
        )
        self.db.add(record)
        await self.db.flush()
        await self.db.refresh(record)
        return AttendanceResponse.model_validate(record)

    # ── clock out ────────────────────────────────────────────────────────────

    async def clock_out(self, tenant_id: str, user_id: UUID) -> AttendanceResponse:
        record = await self._get_today_record(tenant_id, user_id)
        if not record:
            raise NotFoundError("No clock-in record found for today")
        if record.clock_out:
            raise BadRequestError("Already clocked out today")

        now = datetime.now(timezone.utc)
        record.clock_out = now
        record.total_hours = round((now - record.clock_in).total_seconds() / 3600, 2)
        await self.db.flush()
        await self.db.refresh(record)
        return AttendanceResponse.model_validate(record)

    # ── apply leave (date range) ──────────────────────────────────────────────

    async def apply_leave(self, tenant_id: str, user_id: UUID, payload: LeaveRequest) -> list[AttendanceResponse]:
        start = date.fromisoformat(payload.start_date)
        end = date.fromisoformat(payload.end_date)
        if end < start:
            raise BadRequestError("end_date must be >= start_date")

        created = []
        current = start
        while current <= end:
            day_str = current.isoformat()
            # skip if record already exists for this day
            stmt = select(AttendanceRecord).where(
                AttendanceRecord.tenant_id == tenant_id,
                AttendanceRecord.user_id == user_id,
                AttendanceRecord.date == day_str,
                AttendanceRecord.is_deleted == False,
            )
            existing = (await self.db.execute(stmt)).scalar_one_or_none()
            if not existing:
                rec = AttendanceRecord(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    date=day_str,
                    is_leave=True,
                    leave_type=payload.leave_type,
                    notes=payload.reason,
                )
                self.db.add(rec)
                created.append(rec)
            current += timedelta(days=1)

        await self.db.flush()
        for r in created:
            await self.db.refresh(r)
        return [AttendanceResponse.model_validate(r) for r in created]

    # ── list attendance ───────────────────────────────────────────────────────

    async def list_attendance(
        self, tenant_id: str, user_id: UUID, month: str | None
    ) -> dict:
        stmt = (
            select(AttendanceRecord)
            .where(
                AttendanceRecord.tenant_id == tenant_id,
                AttendanceRecord.user_id == user_id,
                AttendanceRecord.is_leave == False,
                AttendanceRecord.is_deleted == False,
            )
            .order_by(AttendanceRecord.date.desc())
        )
        if month:
            stmt = stmt.where(AttendanceRecord.date.like(f"{month}%"))

        rows = (await self.db.execute(stmt)).scalars().all()
        items = [AttendanceResponse.model_validate(r) for r in rows]
        return {"items": items, "total": len(items)}

    # ── list leaves ───────────────────────────────────────────────────────────

    async def list_leaves(
        self, tenant_id: str, user_id: UUID | None, month: str | None
    ) -> dict:
        stmt = (
            select(AttendanceRecord)
            .where(
                AttendanceRecord.tenant_id == tenant_id,
                AttendanceRecord.is_leave == True,
                AttendanceRecord.is_deleted == False,
            )
            .order_by(AttendanceRecord.date.desc())
        )
        if user_id:
            stmt = stmt.where(AttendanceRecord.user_id == user_id)
        if month:
            stmt = stmt.where(AttendanceRecord.date.like(f"{month}%"))

        rows = (await self.db.execute(stmt)).scalars().all()
        items = [AttendanceResponse.model_validate(r) for r in rows]
        return {"items": items, "total": len(items)}

    # ── approve / reject leave ────────────────────────────────────────────────

    async def approve_leave(
        self, record_id: UUID, tenant_id: str, approved: bool
    ) -> AttendanceResponse:
        stmt = select(AttendanceRecord).where(
            AttendanceRecord.id == record_id,
            AttendanceRecord.tenant_id == tenant_id,
            AttendanceRecord.is_leave == True,
            AttendanceRecord.is_deleted == False,
        )
        record = (await self.db.execute(stmt)).scalar_one_or_none()
        if not record:
            raise NotFoundError("Leave record not found")
        record.leave_approved = approved
        await self.db.flush()
        await self.db.refresh(record)
        return AttendanceResponse.model_validate(record)

    # ── stats ─────────────────────────────────────────────────────────────────

    async def get_stats(self, tenant_id: str, user_id: UUID, month: str | None) -> dict:
        base_filter = [
            AttendanceRecord.tenant_id == tenant_id,
            AttendanceRecord.user_id == user_id,
            AttendanceRecord.is_deleted == False,
        ]
        if month:
            base_filter.append(AttendanceRecord.date.like(f"{month}%"))

        stmt = select(
            func.count(AttendanceRecord.id).label("total"),
            func.sum(case((AttendanceRecord.is_leave == False, 1), else_=0)).label("present"),
            func.sum(case((AttendanceRecord.is_leave == True, 1), else_=0)).label("leave"),
            func.sum(case((AttendanceRecord.work_mode == "wfh", 1), else_=0)).label("wfh"),
            func.sum(case((AttendanceRecord.work_mode == "field", 1), else_=0)).label("field"),
            func.avg(
                case((AttendanceRecord.is_leave == False, AttendanceRecord.total_hours), else_=None)
            ).label("avg_hours"),
        ).where(*base_filter)

        row = (await self.db.execute(stmt)).one()
        return {
            "present_days": int(row.present or 0),
            "leave_days": int(row.leave or 0),
            "wfh_days": int(row.wfh or 0),
            "field_days": int(row.field or 0),
            "avg_hours": round(float(row.avg_hours or 0), 1),
        }

    # ── monthly summary (team) ────────────────────────────────────────────────

    async def monthly_summary(self, tenant_id: str, month: str) -> dict:
        stmt = select(
            func.count(AttendanceRecord.id).label("total"),
            func.sum(case((AttendanceRecord.is_leave == False, 1), else_=0)).label("present"),
            func.sum(case((AttendanceRecord.is_leave == True, 1), else_=0)).label("leave"),
            func.sum(case((AttendanceRecord.work_mode == "wfh", 1), else_=0)).label("wfh"),
        ).where(
            AttendanceRecord.tenant_id == tenant_id,
            AttendanceRecord.date.like(f"{month}%"),
            AttendanceRecord.is_deleted == False,
        )
        row = (await self.db.execute(stmt)).one()
        return {
            "month": month,
            "total_records": int(row.total or 0),
            "present_days": int(row.present or 0),
            "leave_days": int(row.leave or 0),
            "wfh_days": int(row.wfh or 0),
        }
