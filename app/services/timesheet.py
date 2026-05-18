from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.base import BaseRepository
from app.models.timesheet import TimeEntry, TimerStatus, ApprovalStatus
from app.schemas.timesheet import TimeEntryCreate, TimeEntryResponse
from app.core.exceptions import NotFoundError, BadRequestError


class TimesheetService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = BaseRepository(TimeEntry, db)

    async def start_timer(self, tenant_id: str, payload: TimeEntryCreate, user_id: UUID):
        entry = await self.repo.create(
            tenant_id=tenant_id,
            user_id=user_id,
            task_id=payload.task_id,
            client_id=payload.client_id,
            description=payload.description,
            is_billable=payload.is_billable,
            started_at=datetime.now(timezone.utc),
            timer_status=TimerStatus.RUNNING,
        )
        return entry

    async def stop_timer(self, entry_id: UUID, tenant_id: str, user_id: UUID):
        entry = await self.repo.get_by_id(entry_id, tenant_id)
        if not entry:
            raise NotFoundError("Time entry not found")
        if entry.user_id != user_id:
            raise BadRequestError("Cannot stop another user's timer")

        ended_at = datetime.now(timezone.utc)
        duration = int((ended_at - entry.started_at).total_seconds() / 60)

        entry = await self.repo.update(
            entry_id, tenant_id,
            ended_at=ended_at,
            duration_minutes=duration,
            timer_status=TimerStatus.STOPPED,
        )
        return entry

    async def list_entries(self, tenant_id: str, user_id: UUID, date_from: str | None, date_to: str | None):
        entries, _ = await self.repo.list(tenant_id=tenant_id, filters={"user_id": user_id})
        return entries

    async def approve_entry(self, entry_id: UUID, tenant_id: str, approved_by: UUID):
        entry = await self.repo.update(entry_id, tenant_id, approval_status=ApprovalStatus.APPROVED, approved_by=approved_by)
        if not entry:
            raise NotFoundError("Time entry not found")
        return entry

    async def pause_timer(self, entry_id: UUID, tenant_id: str, user_id: UUID):
        entry = await self.repo.get_by_id(entry_id, tenant_id)
        if not entry:
            raise NotFoundError("Time entry not found")
        if entry.timer_status != TimerStatus.RUNNING:
            raise BadRequestError("Timer is not running")
        now = datetime.now(timezone.utc)
        elapsed = int((now - entry.started_at).total_seconds() / 60)
        entry = await self.repo.update(
            entry_id, tenant_id,
            timer_status=TimerStatus.PAUSED,
            paused_at=now,
            duration_minutes=(entry.duration_minutes or 0) + elapsed,
        )
        return entry

    async def resume_timer(self, entry_id: UUID, tenant_id: str, user_id: UUID):
        entry = await self.repo.get_by_id(entry_id, tenant_id)
        if not entry:
            raise NotFoundError("Time entry not found")
        if entry.timer_status != TimerStatus.PAUSED:
            raise BadRequestError("Timer is not paused")
        entry = await self.repo.update(
            entry_id, tenant_id,
            timer_status=TimerStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
            paused_at=None,
        )
        return entry

    async def manual_entry(
        self, tenant_id: str, user_id: UUID,
        description: str | None, task_id: UUID | None, client_id: UUID | None,
        start_time: str, end_time: str, is_billable: bool,
    ):
        from datetime import datetime, timezone
        started = datetime.fromisoformat(start_time).replace(tzinfo=timezone.utc)
        ended = datetime.fromisoformat(end_time).replace(tzinfo=timezone.utc)
        if ended <= started:
            raise BadRequestError("end_time must be after start_time")
        duration = int((ended - started).total_seconds() / 60)
        entry = await self.repo.create(
            tenant_id=tenant_id,
            user_id=user_id,
            task_id=task_id,
            client_id=client_id,
            description=description,
            is_billable=is_billable,
            started_at=started,
            ended_at=ended,
            duration_minutes=duration,
            timer_status=TimerStatus.STOPPED,
        )
        return entry
