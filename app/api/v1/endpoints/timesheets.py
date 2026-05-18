"""
Timesheets — live timer, manual entry, billable tracking.
All routes scoped to tenant + current user (employees see own entries, managers see team).
"""
from uuid import UUID
from typing import Annotated, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from pydantic import BaseModel

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.models.timesheet import TimeEntry, TimerStatus, ApprovalStatus
from app.models.client import Client
from app.models.task import Task
from app.utils.response import success_response
from app.core.exceptions import NotFoundError, BadRequestError

router = APIRouter()
StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]
ManagerOrAbove = Annotated[User, Depends(has_role(Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]


# ── Schemas ───────────────────────────────────────────────────────────────────
class TimerStartPayload(BaseModel):
    description: Optional[str] = None
    task_id: Optional[UUID] = None
    client_id: Optional[UUID] = None
    is_billable: bool = True


class ManualEntryPayload(BaseModel):
    description: Optional[str] = None
    task_id: Optional[UUID] = None
    client_id: Optional[UUID] = None
    start_time: str  # ISO datetime
    end_time: str    # ISO datetime
    is_billable: bool = True


class EntryUpdatePayload(BaseModel):
    description: Optional[str] = None
    is_billable: Optional[bool] = None


# ── Helpers ───────────────────────────────────────────────────────────────────
def _fmt(entry: TimeEntry, client_name: str = "", task_title: str = "") -> dict:
    status = str(entry.timer_status)
    return {
        "id": str(entry.id),
        "user_id": str(entry.user_id),
        "task_id": str(entry.task_id) if entry.task_id else None,
        "task_title": task_title,
        "client_id": str(entry.client_id) if entry.client_id else None,
        "client_name": client_name,
        "description": entry.description,
        "started_at": entry.started_at.isoformat(),
        "ended_at": entry.ended_at.isoformat() if entry.ended_at else None,
        "duration_minutes": entry.duration_minutes,
        "is_billable": entry.is_billable,
        "is_running": status == "running",
        "is_paused": status == "paused",
        "timer_status": status,
        "approval_status": str(entry.approval_status),
        "created_at": entry.created_at.isoformat(),
    }


async def _enrich(db, tenant_id: str, entries: list[TimeEntry]) -> list[dict]:
    """Batch-fetch client names and task titles for a list of entries."""
    client_ids = list({e.client_id for e in entries if e.client_id})
    task_ids = list({e.task_id for e in entries if e.task_id})

    client_map: dict = {}
    task_map: dict = {}

    if client_ids:
        rows = await db.execute(
            select(Client.id, Client.display_name)
            .where(Client.id.in_(client_ids), Client.tenant_id == tenant_id)
        )
        client_map = {str(r.id): r.display_name for r in rows.all()}

    if task_ids:
        rows = await db.execute(
            select(Task.id, Task.title)
            .where(Task.id.in_(task_ids), Task.tenant_id == tenant_id)
        )
        task_map = {str(r.id): r.title for r in rows.all()}

    return [_fmt(e, client_map.get(str(e.client_id), ""), task_map.get(str(e.task_id), "")) for e in entries]


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("/active")
async def get_active_timer(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Return the current user's running or paused timer, if any."""
    stmt = select(TimeEntry).where(
        TimeEntry.tenant_id == tenant_id,
        TimeEntry.user_id == current_user.id,
        TimeEntry.timer_status.in_([TimerStatus.RUNNING, TimerStatus.PAUSED]),
        TimeEntry.is_deleted == False,
    )
    entry = (await db.execute(stmt)).scalar_one_or_none()
    if not entry:
        return success_response(None, "No active timer")
    items = await _enrich(db, tenant_id, [entry])
    return success_response(items[0])


@router.get("/stats")
async def get_stats(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    user_id: Optional[UUID] = Query(None),
):
    """Stats for the current user (or a specific user for managers)."""
    target_user = user_id or current_user.id

    stmt = select(TimeEntry).where(
        TimeEntry.tenant_id == tenant_id,
        TimeEntry.user_id == target_user,
        TimeEntry.is_deleted == False,
        TimeEntry.timer_status != TimerStatus.RUNNING,
    )
    if date_from:
        stmt = stmt.where(TimeEntry.started_at >= datetime.fromisoformat(date_from))
    if date_to:
        stmt = stmt.where(TimeEntry.started_at <= datetime.fromisoformat(date_to))

    entries = (await db.execute(stmt)).scalars().all()

    total_minutes = sum(e.duration_minutes or 0 for e in entries)
    billable_minutes = sum(e.duration_minutes or 0 for e in entries if e.is_billable)

    return success_response({
        "total_hours": round(total_minutes / 60, 2),
        "billable_hours": round(billable_minutes / 60, 2),
        "non_billable_hours": round((total_minutes - billable_minutes) / 60, 2),
        "entries": len(entries),
        "billable_entries": sum(1 for e in entries if e.is_billable),
    })


@router.post("/start", status_code=201)
async def start_timer(
    payload: TimerStartPayload,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Start a live timer. Only one running timer allowed per user."""
    # Check for existing running timer
    existing = await db.execute(
        select(TimeEntry).where(
            TimeEntry.tenant_id == tenant_id,
            TimeEntry.user_id == current_user.id,
            TimeEntry.timer_status == TimerStatus.RUNNING,
            TimeEntry.is_deleted == False,
        )
    )
    if existing.scalar_one_or_none():
        raise BadRequestError("You already have a running timer. Stop it before starting a new one.")

    entry = TimeEntry(
        tenant_id=tenant_id,
        user_id=current_user.id,
        task_id=payload.task_id,
        client_id=payload.client_id,
        description=payload.description,
        is_billable=payload.is_billable,
        started_at=datetime.now(timezone.utc),
        timer_status=TimerStatus.RUNNING,
    )
    db.add(entry)
    await db.flush()
    return success_response(_fmt(entry), "Timer started")


@router.post("/{entry_id}/stop")
async def stop_timer(
    entry_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Stop a running or paused timer and calculate total duration."""
    stmt = select(TimeEntry).where(
        TimeEntry.id == entry_id,
        TimeEntry.tenant_id == tenant_id,
        TimeEntry.is_deleted == False,
    )
    entry = (await db.execute(stmt)).scalar_one_or_none()
    if not entry:
        raise NotFoundError("Time entry not found")
    if str(entry.user_id) != str(current_user.id):
        raise BadRequestError("Cannot stop another user's timer")
    if entry.timer_status == TimerStatus.STOPPED:
        raise BadRequestError("Timer is already stopped")

    ended_at = datetime.now(timezone.utc)
    entry.ended_at = ended_at

    # If paused, duration_minutes already accumulated; just finalize
    if entry.timer_status == TimerStatus.PAUSED:
        entry.timer_status = TimerStatus.STOPPED
    else:
        # Running — add elapsed since last start
        elapsed = max(1, int((ended_at - entry.started_at).total_seconds() / 60))
        entry.duration_minutes = (entry.duration_minutes or 0) + elapsed
        entry.timer_status = TimerStatus.STOPPED

    await db.flush()
    return success_response(_fmt(entry), "Timer stopped")


@router.post("/{entry_id}/pause")
async def pause_timer(
    entry_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Pause a running timer, accumulating elapsed minutes so far."""
    stmt = select(TimeEntry).where(
        TimeEntry.id == entry_id,
        TimeEntry.tenant_id == tenant_id,
        TimeEntry.is_deleted == False,
    )
    entry = (await db.execute(stmt)).scalar_one_or_none()
    if not entry:
        raise NotFoundError("Time entry not found")
    if str(entry.user_id) != str(current_user.id):
        raise BadRequestError("Cannot pause another user's timer")
    if entry.timer_status != TimerStatus.RUNNING:
        raise BadRequestError("Only a running timer can be paused")

    now = datetime.now(timezone.utc)
    elapsed = max(0, int((now - entry.started_at).total_seconds() / 60))
    entry.duration_minutes = (entry.duration_minutes or 0) + elapsed
    entry.timer_status = TimerStatus.PAUSED
    await db.flush()
    return success_response(_fmt(entry), "Timer paused")


@router.post("/{entry_id}/resume")
async def resume_timer(
    entry_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Resume a paused timer. Resets started_at to now so elapsed is tracked correctly."""
    stmt = select(TimeEntry).where(
        TimeEntry.id == entry_id,
        TimeEntry.tenant_id == tenant_id,
        TimeEntry.is_deleted == False,
    )
    entry = (await db.execute(stmt)).scalar_one_or_none()
    if not entry:
        raise NotFoundError("Time entry not found")
    if str(entry.user_id) != str(current_user.id):
        raise BadRequestError("Cannot resume another user's timer")
    if entry.timer_status != TimerStatus.PAUSED:
        raise BadRequestError("Only a paused timer can be resumed")

    # Check no other running timer exists
    conflict = await db.execute(
        select(TimeEntry).where(
            TimeEntry.tenant_id == tenant_id,
            TimeEntry.user_id == current_user.id,
            TimeEntry.timer_status == TimerStatus.RUNNING,
            TimeEntry.is_deleted == False,
        )
    )
    if conflict.scalar_one_or_none():
        raise BadRequestError("Stop your running timer before resuming another")

    entry.started_at = datetime.now(timezone.utc)
    entry.timer_status = TimerStatus.RUNNING
    await db.flush()
    return success_response(_fmt(entry), "Timer resumed")


@router.post("/manual", status_code=201)
async def manual_entry(
    payload: ManualEntryPayload,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Create a manual time entry with explicit start/end times."""
    try:
        start = datetime.fromisoformat(payload.start_time.replace("Z", "+00:00"))
        end = datetime.fromisoformat(payload.end_time.replace("Z", "+00:00"))
    except ValueError:
        raise BadRequestError("Invalid datetime format. Use ISO 8601.")

    if end <= start:
        raise BadRequestError("end_time must be after start_time")

    duration = max(1, int((end - start).total_seconds() / 60))
    entry = TimeEntry(
        tenant_id=tenant_id,
        user_id=current_user.id,
        task_id=payload.task_id,
        client_id=payload.client_id,
        description=payload.description,
        started_at=start,
        ended_at=end,
        duration_minutes=duration,
        is_billable=payload.is_billable,
        timer_status=TimerStatus.STOPPED,
    )
    db.add(entry)
    await db.flush()
    return success_response(_fmt(entry), "Manual entry created")


@router.get("")
async def list_entries(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    user_id: Optional[UUID] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    is_billable: Optional[bool] = Query(None),
    approval_status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    """List time entries with filters. Employees see own; managers can filter by user."""
    from app.core.permissions import Role as PermRole
    is_manager = current_user.role in (PermRole.MANAGER, PermRole.ADMIN, PermRole.SUPER_ADMIN)

    # For approval_status filter without explicit user_id, managers see all users
    if approval_status and not user_id and is_manager:
        target = None  # no user filter — show all
    else:
        target = user_id or current_user.id

    stmt = select(TimeEntry).where(
        TimeEntry.tenant_id == tenant_id,
        TimeEntry.is_deleted == False,
    )
    if target:
        stmt = stmt.where(TimeEntry.user_id == target)
    if date_from:
        stmt = stmt.where(TimeEntry.started_at >= datetime.fromisoformat(date_from))
    if date_to:
        stmt = stmt.where(TimeEntry.started_at <= datetime.fromisoformat(date_to + "T23:59:59"))
    if is_billable is not None:
        stmt = stmt.where(TimeEntry.is_billable == is_billable)
    if approval_status:
        stmt = stmt.where(TimeEntry.approval_status == approval_status)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = stmt.order_by(TimeEntry.started_at.desc()).offset((page - 1) * page_size).limit(page_size)
    entries = (await db.execute(stmt)).scalars().all()

    items = await _enrich(db, tenant_id, entries)
    return success_response({"items": items, "total": total})


@router.patch("/{entry_id}")
async def update_entry(
    entry_id: UUID,
    payload: EntryUpdatePayload,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    stmt = select(TimeEntry).where(
        TimeEntry.id == entry_id, TimeEntry.tenant_id == tenant_id, TimeEntry.is_deleted == False
    )
    entry = (await db.execute(stmt)).scalar_one_or_none()
    if not entry:
        raise NotFoundError("Time entry not found")
    if payload.description is not None:
        entry.description = payload.description
    if payload.is_billable is not None:
        entry.is_billable = payload.is_billable
    await db.flush()
    return success_response(_fmt(entry), "Entry updated")


@router.post("/{entry_id}/approve")
async def approve_entry(
    entry_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: ManagerOrAbove,
):
    stmt = select(TimeEntry).where(
        TimeEntry.id == entry_id, TimeEntry.tenant_id == tenant_id, TimeEntry.is_deleted == False
    )
    entry = (await db.execute(stmt)).scalar_one_or_none()
    if not entry:
        raise NotFoundError("Time entry not found")
    entry.approval_status = ApprovalStatus.APPROVED
    await db.flush()
    return success_response(_fmt(entry), "Entry approved")


@router.delete("/{entry_id}", status_code=204)
async def delete_entry(
    entry_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    stmt = select(TimeEntry).where(
        TimeEntry.id == entry_id, TimeEntry.tenant_id == tenant_id, TimeEntry.is_deleted == False
    )
    entry = (await db.execute(stmt)).scalar_one_or_none()
    if not entry:
        raise NotFoundError("Time entry not found")
    entry.is_deleted = True
    await db.flush()
