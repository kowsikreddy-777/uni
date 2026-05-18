from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator, model_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore",   # silently ignore any extra env vars (e.g. POSTGRES_USER for docker-compose)
    )

    # App
    PROJECT_NAME: str = "Universal Practice Management Platform"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    DEBUG: bool = False
    ENVIRONMENT: str = "production"

    # Security
    SECRET_KEY: str = "change-this-super-secret-key-in-production-min-32-chars"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    OTP_EXPIRE_MINUTES: int = 10

    @field_validator("SECRET_KEY")
    @classmethod
    def secret_key_must_be_strong(cls, v: str) -> str:
        weak_defaults = {
            "change-this-super-secret-key-in-production-min-32-chars",
            "your-super-secret-key-change-this-in-production-min-32-chars",
        }
        if v in weak_defaults or len(v) < 32:
            raise ValueError(
                "SECRET_KEY is insecure. Set a strong random value in .env — "
                f"generate one with: python -c \"import secrets; print(secrets.token_hex(32))\""
            )
        return v

    @model_validator(mode="after")
    def warn_open_cors_in_production(self) -> "Settings":
        if self.ENVIRONMENT == "production":
            if self.ALLOWED_ORIGINS == ["*"]:
                raise ValueError(
                    "ALLOWED_ORIGINS is set to ['*'] in production. "
                    "Set ALLOWED_ORIGINS to your actual frontend domain(s) in .env, "
                    "e.g. ALLOWED_ORIGINS='[\"https://app.yourdomain.com\"]'"
                )
            if self.ALLOWED_HOSTS == ["*"]:
                raise ValueError(
                    "ALLOWED_HOSTS is set to ['*'] in production. "
                    "Set ALLOWED_HOSTS to your actual domain(s) in .env, "
                    "e.g. ALLOWED_HOSTS='[\"app.yourdomain.com\"]'"
                )
        return self

    # Database — exact SOW spec
    DATABASE_URL: str = "postgresql://postgres:0987654321@localhost:5432/upmp_db"
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 40

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    CACHE_TTL_SECONDS: int = 300

    # CORS & Hosts — override in production via env vars
    # e.g. ALLOWED_ORIGINS='["https://app.yourdomain.com"]'
    ALLOWED_ORIGINS: List[str] = ["*"]
    ALLOWED_HOSTS: List[str] = ["*"]

    # Tenant resolution
    TENANT_HEADER: str = "X-Tenant-ID"
    SUPER_ADMIN_DOMAIN: str = "admin.platform.com"

    # File Storage
    STORAGE_BACKEND: str = "local"   # "s3" | "local"
    LOCAL_UPLOAD_DIR: str = "uploads"
    AWS_S3_BUCKET: str = ""
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_REGION: str = "ap-south-1"

    # Email (SendGrid)
    SENDGRID_API_KEY: str = ""
    EMAIL_FROM: str = "noreply@platform.com"

    # Email (SMTP fallback — used when SENDGRID_API_KEY is not set)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_TLS: bool = True

    # SMS (MSG91)
    MSG91_API_KEY: str = ""
    MSG91_SENDER_ID: str = "PLFORM"

    # WhatsApp (Meta Business API)
    WHATSAPP_API_URL: str = ""
    WHATSAPP_TOKEN: str = ""

    # Razorpay
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    # GST API
    GST_API_KEY: str = ""
    GST_API_BASE_URL: str = "https://sandbox.api.gst.gov.in/commonapi/v1.1"

    # MCA API
    MCA_API_KEY: str = ""
    MCA_API_BASE_URL: str = "https://api.mca.gov.in/v3"

    # Tally ERP
    TALLY_HOST: str = "localhost"
    TALLY_PORT: int = 9000

    # Zoho Books
    ZOHO_CLIENT_ID: str = ""
    ZOHO_CLIENT_SECRET: str = ""
    ZOHO_ORGANIZATION_ID: str = ""

    # Google Calendar
    GOOGLE_CALENDAR_CREDENTIALS_JSON: str = ""

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # Sentry
    SENTRY_DSN: str = ""

    # PayU
    PAYU_MERCHANT_KEY: str = ""
    PAYU_MERCHANT_SALT: str = ""

    # Firebase FCM
    FCM_SERVER_KEY: str = ""

    # Frontend URL (used for password reset links etc.)
    FRONTEND_URL: str = "http://localhost:3000"
    PORTAL_URL: str = "http://localhost:3000/portal"
    API_BASE_URL: str = "http://localhost:8000"

    # Slack
    SLACK_WEBHOOK_URL: str = ""
    SLACK_BOT_TOKEN: str = ""

    # GitHub
    GITHUB_TOKEN: str = ""

    # QuickBooks Online
    QUICKBOOKS_CLIENT_ID: str = ""
    QUICKBOOKS_CLIENT_SECRET: str = ""
    QUICKBOOKS_REALM_ID: str = ""
    QUICKBOOKS_ACCESS_TOKEN: str = ""

    # Microsoft Outlook Calendar
    OUTLOOK_ACCESS_TOKEN: str = ""
    OUTLOOK_TENANT_ID: str = ""

    # OpenAI
    OPENAI_API_KEY: str = ""


settings = Settings()
