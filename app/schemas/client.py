import re
from uuid import UUID
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, field_validator
from app.schemas.common import PaginatedResponse

_PHONE_RE = re.compile(r"^\+?[\d\s\-]{7,20}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z]{1}[A-Z\d]{1}[Z]{1}[A-Z\d]{1}$")
_PAN_RE   = re.compile(r"^[A-Z]{5}\d{4}[A-Z]{1}$")


class ClientCreate(BaseModel):
    display_name: str
    client_type: str = "individual"
    status: str = "active"
    email: Optional[str] = None
    phone: Optional[str] = None
    alternate_phone: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None
    pan: Optional[str] = None
    gstin: Optional[str] = None
    aadhaar: Optional[str] = None
    cin: Optional[str] = None
    assigned_to: Optional[UUID] = None
    notes: Optional[str] = None
    tags: Optional[str] = None
    file_number: Optional[str] = None   # CA-specific: e.g. "CA-0042"
    client_group: Optional[str] = None  # e.g. "GST Group", "ITR Group"

    @field_validator("display_name")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("display_name cannot be empty")
        return v

    @field_validator("email")
    @classmethod
    def email_format(cls, v: Optional[str]) -> Optional[str]:
        if v and not _EMAIL_RE.match(v):
            raise ValueError("invalid email format")
        return v

    @field_validator("phone", "alternate_phone")
    @classmethod
    def phone_format(cls, v: Optional[str]) -> Optional[str]:
        if v and not _PHONE_RE.match(v):
            raise ValueError("phone number format is invalid")
        return v

    @field_validator("gstin")
    @classmethod
    def gstin_format(cls, v: Optional[str]) -> Optional[str]:
        if v and not _GSTIN_RE.match(v.upper()):
            raise ValueError("invalid GSTIN format")
        return v.upper() if v else v

    @field_validator("pan")
    @classmethod
    def pan_format(cls, v: Optional[str]) -> Optional[str]:
        if v and not _PAN_RE.match(v.upper()):
            raise ValueError("invalid PAN format (e.g. ABCDE1234F)")
        return v.upper() if v else v

    @field_validator("client_type")
    @classmethod
    def valid_client_type(cls, v: str) -> str:
        allowed = {"individual", "company", "partnership", "llp", "trust", "huf"}
        if v not in allowed:
            raise ValueError(f"client_type must be one of {sorted(allowed)}")
        return v


class ClientUpdate(BaseModel):
    display_name: Optional[str] = None
    client_type: Optional[str] = None
    status: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    alternate_phone: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None
    pan: Optional[str] = None
    gstin: Optional[str] = None
    aadhaar: Optional[str] = None
    cin: Optional[str] = None
    assigned_to: Optional[UUID] = None
    notes: Optional[str] = None
    tags: Optional[str] = None
    portal_enabled: Optional[bool] = None
    file_number: Optional[str] = None
    client_group: Optional[str] = None


class ClientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_name: str
    client_type: str
    status: str
    email: Optional[str] = None
    phone: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None
    address: Optional[str] = None
    pan: Optional[str] = None
    gstin: Optional[str] = None
    assigned_to: Optional[UUID] = None
    portal_enabled: bool = False
    tags: Optional[str] = None
    notes: Optional[str] = None
    file_number: Optional[str] = None
    client_group: Optional[str] = None
    created_at: datetime


class ClientListResponse(PaginatedResponse):
    items: List[ClientResponse]
