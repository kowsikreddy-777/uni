from uuid import UUID
from typing import Annotated, Optional
from fastapi import APIRouter, Depends, Query

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.schemas.attendance import ClockInRequest, LeaveRequest
from app.services.attendance import AttendanceService
from app.utils.response import success_response

router = APIRouter()

StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]
ManagerOrAbove = Annotated[User, Depends(has_role(Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]


# ── Stats (MUST be before /{id} routes) ──────────────────────────────────────

@router.get("/stats")
async def get_stats(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    user_id: Optional[UUID] = Query(None),
    month: Optional[str] = Query(None, description="YYYY-MM"),
):
    svc = AttendanceService(db)
    data = await svc.get_stats(
        tenant_id=tenant_id,
        user_id=user_id or current_user.id,
        month=month,
    )
    return success_response(data)


# ── Summary (team, MUST be before /{id}) ─────────────────────────────────────

@router.get("/summary")
async def attendance_summary(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    month: str = Query(..., description="YYYY-MM"),
):
    svc = AttendanceService(db)
    data = await svc.monthly_summary(tenant_id=tenant_id, month=month)
    return success_response(data)


# ── Leave balance (MUST be before /{id}) ─────────────────────────────────────

@router.get("/leave-balance")
async def get_leave_balance(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    user_id: Optional[UUID] = None,
    year: Optional[int] = None,
):
    from sqlalchemy import select, func, case
    from app.models.timesheet import AttendanceRecord
    from datetime import datetime, timezone

    target_user = user_id or current_user.id
    target_year = year or datetime.now(timezone.utc).year
    year_prefix = str(target_year)

    stmt = select(
        func.sum(case((AttendanceRecord.leave_type == "casual", 1), else_=0)).label("casual_taken"),
        func.sum(case((AttendanceRecord.leave_type == "sick", 1), else_=0)).label("sick_taken"),
        func.sum(case((AttendanceRecord.leave_type == "pl", 1), else_=0)).label("pl_taken"),
    ).where(
        AttendanceRecord.user_id == target_user,
        AttendanceRecord.tenant_id == tenant_id,
        AttendanceRecord.is_leave == True,
        AttendanceRecord.leave_approved == True,
        AttendanceRecord.date.like(f"{year_prefix}%"),
        AttendanceRecord.is_deleted == False,
    )
    row = (await db.execute(stmt)).one()

    CASUAL = 12
    SICK = 12
    PL = 15

    return success_response({
        "user_id": str(target_user),
        "year": target_year,
        "casual_leave": {"entitled": CASUAL, "taken": row.casual_taken or 0, "balance": CASUAL - (row.casual_taken or 0)},
        "sick_leave": {"entitled": SICK, "taken": row.sick_taken or 0, "balance": SICK - (row.sick_taken or 0)},
        "paid_leave": {"entitled": PL, "taken": row.pl_taken or 0, "balance": PL - (row.pl_taken or 0)},
    }, "Leave balance")


# ── Leaves list (MUST be before /{id}) ───────────────────────────────────────

@router.get("/leaves")
async def list_leaves(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    user_id: Optional[UUID] = Query(None),
    month: Optional[str] = Query(None, description="YYYY-MM"),
):
    svc = AttendanceService(db)
    # Non-managers can only see their own leaves
    from app.core.permissions import Role
    is_manager = current_user.role in (Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN)
    target_user = user_id if (is_manager and user_id) else current_user.id
    data = await svc.list_leaves(tenant_id=tenant_id, user_id=target_user, month=month)
    return success_response(data)


# ── Clock in ──────────────────────────────────────────────────────────────────

@router.post("/clock-in")
async def clock_in(
    payload: ClockInRequest,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    svc = AttendanceService(db)
    result = await svc.clock_in(tenant_id=tenant_id, user_id=current_user.id, payload=payload)
    return success_response(result.model_dump(), "Clocked in successfully")


# ── Clock out ─────────────────────────────────────────────────────────────────

@router.patch("/clock-out")
async def clock_out(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    svc = AttendanceService(db)
    result = await svc.clock_out(tenant_id=tenant_id, user_id=current_user.id)
    return success_response(result.model_dump(), "Clocked out successfully")


# ── List attendance ───────────────────────────────────────────────────────────

@router.get("")
async def list_attendance(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    user_id: Optional[UUID] = Query(None),
    month: Optional[str] = Query(None, description="YYYY-MM"),
):
    svc = AttendanceService(db)
    from app.core.permissions import Role
    is_manager = current_user.role in (Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN)
    target_user = user_id if (is_manager and user_id) else current_user.id
    data = await svc.list_attendance(tenant_id=tenant_id, user_id=target_user, month=month)
    return success_response(data)


# ── Apply leave ───────────────────────────────────────────────────────────────

@router.post("/leave")
async def apply_leave(
    payload: LeaveRequest,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    svc = AttendanceService(db)
    results = await svc.apply_leave(tenant_id=tenant_id, user_id=current_user.id, payload=payload)
    return success_response(
        {"created": len(results), "records": [r.model_dump() for r in results]},
        f"Leave requested for {len(results)} day(s)",
    )


# ── Approve / reject leave ────────────────────────────────────────────────────

@router.patch("/{record_id}/approve-leave")
async def approve_leave(
    record_id: UUID,
    approved: bool,
    db: DBSession,
    tenant_id: TenantID,
    current_user: ManagerOrAbove,
):
    svc = AttendanceService(db)
    result = await svc.approve_leave(record_id=record_id, tenant_id=tenant_id, approved=approved)
    status = "approved" if approved else "rejected"
    return success_response(result.model_dump(), f"Leave {status}")
