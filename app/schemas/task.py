from uuid import UUID
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict
from app.schemas.common import PaginatedResponse


class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    priority: str = "MEDIUM"
    client_id: Optional[UUID] = None
    assigned_to: Optional[UUID] = None
    parent_task_id: Optional[UUID] = None
    due_date: Optional[datetime] = None
    estimated_hours: Optional[int] = None
    is_recurring: bool = False
    recurrence_rule: Optional[str] = None
    tags: Optional[str] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    assigned_to: Optional[UUID] = None
    due_date: Optional[datetime] = None
    estimated_hours: Optional[int] = None
    workflow_stage: Optional[str] = None
    tags: Optional[str] = None


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: Optional[str]
    status: str
    priority: str
    client_id: Optional[UUID]
    assigned_to: Optional[UUID]
    created_by: UUID
    parent_task_id: Optional[UUID]
    due_date: Optional[datetime]
    completed_at: Optional[datetime]
    estimated_hours: Optional[int]
    is_recurring: bool
    tags: Optional[str]
    is_verified: bool = False
    reviewer_id: Optional[UUID] = None
    created_at: datetime

    @classmethod
    def model_validate(cls, obj, *args, **kwargs):
        instance = super().model_validate(obj, *args, **kwargs)
        # Normalize enum values to lowercase for frontend compatibility
        if instance.status:
            instance.status = instance.status.lower()
        if instance.priority:
            instance.priority = instance.priority.lower()
        return instance


class TaskListResponse(PaginatedResponse):
    items: List[TaskResponse]


# ── Checklist schemas ─────────────────────────────────────────────────────────
class ChecklistItemCreate(BaseModel):
    title: str
    sort_order: int = 0


class ChecklistItemUpdate(BaseModel):
    title: Optional[str] = None
    is_completed: Optional[bool] = None
    sort_order: Optional[int] = None


class ChecklistItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    title: str
    is_completed: bool
    completed_by: Optional[UUID]
    completed_at: Optional[datetime]
    sort_order: int
    created_at: datetime
