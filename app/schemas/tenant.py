from uuid import UUID
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class TenantCreate(BaseModel):
    name: str
    slug: str
    industry: str
    domain: Optional[str] = None
    timezone: str = "Asia/Kolkata"
    currency: str = "INR"


class TenantUpdate(BaseModel):
    name: Optional[str] = None
    domain: Optional[str] = None
    status: Optional[str] = None
    logo_url: Optional[str] = None
    primary_color: Optional[str] = None
    subscription_plan: Optional[str] = None
    max_users: Optional[int] = None


class TenantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    industry: str
    status: str
    domain: Optional[str] = None
    timezone: str
    currency: str
    subscription_plan: str
    logo_url: Optional[str] = None
    primary_color: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    sms_credits: int = 1000
    created_at: datetime
