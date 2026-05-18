"""Create all missing tables that weren't in the initial migration."""
import asyncio
import asyncpg

SQL = """
-- Performance Reviews
CREATE TABLE IF NOT EXISTS performance_reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reviewer_id UUID NOT NULL REFERENCES users(id),
    review_period VARCHAR(50) NOT NULL,
    rating VARCHAR(10) NOT NULL,
    goals VARCHAR(2000),
    achievements VARCHAR(2000),
    areas_of_improvement VARCHAR(2000),
    comments VARCHAR(2000),
    review_date TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_deleted BOOLEAN NOT NULL DEFAULT false,
    deleted_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_performance_reviews_user_id ON performance_reviews(user_id);
CREATE INDEX IF NOT EXISTS ix_performance_reviews_tenant_id ON performance_reviews(tenant_id);

-- Ensure security_logs exists
CREATE TABLE IF NOT EXISTS security_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action VARCHAR(100) NOT NULL,
    ip_address VARCHAR(50),
    user_agent TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'success',
    detail TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_deleted BOOLEAN NOT NULL DEFAULT false,
    deleted_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_security_logs_user_id ON security_logs(user_id);

-- Ensure user_settings exists
CREATE TABLE IF NOT EXISTS user_settings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    notifications_enabled BOOLEAN NOT NULL DEFAULT true,
    email_notifications BOOLEAN NOT NULL DEFAULT true,
    push_notifications BOOLEAN NOT NULL DEFAULT true,
    task_alerts BOOLEAN NOT NULL DEFAULT true,
    invoice_alerts BOOLEAN NOT NULL DEFAULT true,
    compliance_reminders BOOLEAN NOT NULL DEFAULT true,
    leave_alerts BOOLEAN NOT NULL DEFAULT true,
    dark_mode BOOLEAN NOT NULL DEFAULT false,
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    timezone VARCHAR(50) NOT NULL DEFAULT 'Asia/Kolkata',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_deleted BOOLEAN NOT NULL DEFAULT false,
    deleted_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_user_settings_user_id ON user_settings(user_id);

-- Add missing columns to tenants if not exist
DO $$ BEGIN
    ALTER TABLE tenants ADD COLUMN IF NOT EXISTS address TEXT;
    ALTER TABLE tenants ADD COLUMN IF NOT EXISTS contact_email VARCHAR(255);
    ALTER TABLE tenants ADD COLUMN IF NOT EXISTS contact_phone VARCHAR(30);
EXCEPTION WHEN others THEN NULL;
END $$;

-- Add missing columns to users if not exist
DO $$ BEGIN
    ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_url VARCHAR(500);
    ALTER TABLE users ADD COLUMN IF NOT EXISTS department VARCHAR(100);
    ALTER TABLE users ADD COLUMN IF NOT EXISTS designation VARCHAR(100);
EXCEPTION WHEN others THEN NULL;
END $$;
"""

async def main():
    conn = await asyncpg.connect("postgresql://postgres:1234@localhost:5432/upmp_db")
    await conn.execute(SQL)
    await conn.close()
    print("All missing tables and columns created successfully.")

asyncio.run(main())
