from uuid import UUID
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict
from app.schemas.common import PaginatedResponse


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    original_filename: str
    file_size: Optional[int]
    mime_type: Optional[str]
    version: int
    client_id: Optional[UUID]
    task_id: Optional[UUID]
    folder: Optional[str]
    is_client_visible: bool
    tags: Optional[str]
    created_at: datetime


class DocumentInOutCreate(BaseModel):
    document_id: Optional[UUID] = None
    client_id: Optional[UUID] = None
    action: str  # "in" | "out"
    party_name: Optional[str] = None
    purpose: Optional[str] = None
    action_date: Optional[datetime] = None
    remarks: Optional[str] = None


class DocumentInOutResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    document_id: Optional[UUID]
    client_id: Optional[UUID]
    action: str
    party_name: Optional[str]
    purpose: Optional[str]
    handled_by: UUID
    action_date: datetime
    remarks: Optional[str]
    created_at: datetime
