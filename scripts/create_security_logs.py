"""Create security_logs and user_settings tables if they don't exist."""
import asyncio
import asyncpg

SQL = """
CREATE TABLE IF NOT EXISTS user_settings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    notifications_enabled BOOLEAN NOT NULL DEFAULT true,
    email_notifications   BOOLEAN NOT NULL DEFAULT true,
    push_notifications    BOOLEAN NOT NULL DEFAULT true,
    task_alerts           BOOLEAN NOT NULL DEFAULT true,
    invoice_alerts        BOOLEAN NOT NULL DEFAULT true,
    compliance_reminders  BOOLEAN NOT NULL DEFAULT true,
    leave_alerts          BOOLEAN NOT NULL DEFAULT true,
    dark_mode             BOOLEAN NOT NULL DEFAULT false,
    language              VARCHAR(10) NOT NULL DEFAULT 'en',
    timezone              VARCHAR(50) NOT NULL DEFAULT 'Asia/Kolkata',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_deleted  BOOLEAN NOT NULL DEFAULT false,
    deleted_at  TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_user_settings_user_id ON user_settings(user_id);

CREATE TABLE IF NOT EXISTS security_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action     VARCHAR(100) NOT NULL,
    ip_address VARCHAR(50),
    user_agent TEXT,
    status     VARCHAR(20) NOT NULL DEFAULT 'success',
    detail     TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_deleted BOOLEAN NOT NULL DEFAULT false,
    deleted_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_security_logs_user_id ON security_logs(user_id);
"""

async def main():
    conn = await asyncpg.connect("postgresql://postgres:1234@localhost:5432/upmp_db")
    await conn.execute(SQL)
    await conn.close()
    print("Tables created (or already exist): user_settings, security_logs")

asyncio.run(main())
