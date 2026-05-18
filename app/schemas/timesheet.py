from uuid import UUID
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class TimeEntryCreate(BaseModel):
    task_id: Optional[UUID] = None
    client_id: Optional[UUID] = None
    description: Optional[str] = None
    is_billable: bool = True
    hourly_rate: Optional[float] = None


class TimeEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    task_id: Optional[UUID]
    client_id: Optional[UUID]
    description: Optional[str]
    started_at: datetime
    ended_at: Optional[datetime]
    duration_minutes: Optional[int]
    is_billable: bool
    timer_status: str
    approval_status: str
    created_at: datetime
