from uuid import UUID
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class ClockInRequest(BaseModel):
    work_mode: str = "office"  # office | wfh | field


class LeaveRequest(BaseModel):
    start_date: str   # YYYY-MM-DD
    end_date: str     # YYYY-MM-DD
    leave_type: str   # casual | sick | pl
    reason: Optional[str] = None


class LeaveApprovalRequest(BaseModel):
    approved: bool


class AttendanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    date: str
    clock_in: Optional[datetime] = None
    clock_out: Optional[datetime] = None
    work_mode: Optional[str] = None
    total_hours: Optional[float] = None
    is_leave: bool = False
    leave_type: Optional[str] = None
    leave_approved: Optional[bool] = None
    notes: Optional[str] = None
    created_at: datetime
