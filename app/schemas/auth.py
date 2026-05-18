from uuid import UUID
from pydantic import BaseModel, EmailStr, Field
from pydantic import ConfigDict


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "admin@sharma-ca.com",
                "password": "Password@123",
                "tenant_id": "37eb7e83-d414-4c86-96c4-191a68da42f1"
            }
        }
    )
    email: EmailStr
    password: str
    tenant_id: UUID


class RefreshRequest(BaseModel):
    refresh_token: str


class OTPRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "phone": "+919876543210",
                "email": "emp1@sharma-ca.com",
                "tenant_id": "37eb7e83-d414-4c86-96c4-191a68da42f1"
            }
        }
    )
    phone: str | None = None   # provide phone OR email
    email: str | None = None
    tenant_id: UUID


class OTPVerifyRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "phone": "+919876543210",
                "email": "emp1@sharma-ca.com",
                "otp": "123456",
                "tenant_id": "37eb7e83-d414-4c86-96c4-191a68da42f1"
            }
        }
    )
    phone: str | None = None   # provide phone OR email (same as request)
    email: str | None = None
    otp: str
    tenant_id: UUID


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    role: str
