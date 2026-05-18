from typing import Optional, List
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel
from app.models.compliance import ComplianceFrequency, ComplianceStatus


class ComplianceBase(BaseModel):
    title: str
    description: Optional[str] = None
    industry: str
    form_type: Optional[str] = None
    frequency: ComplianceFrequency
    due_date: datetime
    client_id: Optional[UUID] = None
    assigned_to: Optional[UUID] = None
    reminder_days_before: int = 7
    notes: Optional[str] = None


class ComplianceCreate(ComplianceBase):
    pass


class ComplianceUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[ComplianceStatus] = None
    due_date: Optional[datetime] = None
    assigned_to: Optional[UUID] = None
    reminder_days_before: Optional[int] = None
    notes: Optional[str] = None


class ComplianceResponse(ComplianceBase):
    id: UUID
    tenant_id: UUID
    status: ComplianceStatus
    auto_task_generated: bool
    task_id: Optional[UUID] = None
    govt_api_ref: Optional[str] = None
    last_synced_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ComplianceListResponse(BaseModel):
    items: List[ComplianceResponse]
    total: int
    page: int
    page_size: int
