"""add_super_admin_tables_coupons_webhook_logs_broadcasts

Revision ID: 0ddca0706c1a
Revises: z3a4b5c6d7e8
Create Date: 2026-04-09
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0ddca0706c1a'
down_revision = 'z3a4b5c6d7e8'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── coupons ───────────────────────────────────────────────────────────────
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE discounttype AS ENUM ('percent', 'fixed');
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$;
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS coupons (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(50) NOT NULL UNIQUE,
            description VARCHAR(255),
            discount_type discounttype NOT NULL DEFAULT 'percent',
            discount_value NUMERIC(10,2) NOT NULL DEFAULT 0,
            max_uses INTEGER,
            uses_count INTEGER NOT NULL DEFAULT 0,
            valid_from TIMESTAMP WITH TIME ZONE,
            valid_until TIMESTAMP WITH TIME ZONE,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            applicable_plan VARCHAR(100),
            is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_coupons_code ON coupons (code)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_coupons_id ON coupons (id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_coupons_is_deleted ON coupons (is_deleted)")

    # ── coupon_redemptions ────────────────────────────────────────────────────
    op.execute("""
        CREATE TABLE IF NOT EXISTS coupon_redemptions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id),
            coupon_id UUID NOT NULL REFERENCES coupons(id),
            redeemed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            plan_slug VARCHAR(100),
            is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_coupon_redemptions_coupon_id ON coupon_redemptions (coupon_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_coupon_redemptions_tenant_id ON coupon_redemptions (tenant_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_coupon_redemptions_id ON coupon_redemptions (id)")

    # ── webhook_logs ──────────────────────────────────────────────────────────
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE webhooklogstatus AS ENUM ('success', 'failure', 'pending');
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$;
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS webhook_logs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            gateway VARCHAR(50) NOT NULL DEFAULT 'razorpay',
            event_type VARCHAR(100) NOT NULL,
            gateway_order_id VARCHAR(200),
            gateway_payment_id VARCHAR(200),
            status webhooklogstatus NOT NULL DEFAULT 'pending',
            raw_payload TEXT,
            error_message TEXT,
            tenant_id UUID REFERENCES tenants(id) ON DELETE SET NULL,
            retry_count INTEGER NOT NULL DEFAULT 0,
            processed_at TIMESTAMP WITH TIME ZONE,
            is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_webhook_logs_event_type ON webhook_logs (event_type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_webhook_logs_gateway_order_id ON webhook_logs (gateway_order_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_webhook_logs_gateway_payment_id ON webhook_logs (gateway_payment_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_webhook_logs_tenant_id ON webhook_logs (tenant_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_webhook_logs_id ON webhook_logs (id)")

    # ── global_broadcasts ─────────────────────────────────────────────────────
    op.execute("""
        CREATE TABLE IF NOT EXISTS global_broadcasts (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            message TEXT NOT NULL,
            push_alert BOOLEAN NOT NULL DEFAULT FALSE,
            sent_by UUID NOT NULL REFERENCES users(id),
            sent_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            recipient_count INTEGER NOT NULL DEFAULT 0,
            is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_global_broadcasts_id ON global_broadcasts (id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS global_broadcasts CASCADE")
    op.execute("DROP TABLE IF EXISTS webhook_logs CASCADE")
    op.execute("DROP TABLE IF EXISTS coupon_redemptions CASCADE")
    op.execute("DROP TABLE IF EXISTS coupons CASCADE")
    op.execute("DROP TYPE IF EXISTS webhooklogstatus")
    op.execute("DROP TYPE IF EXISTS discounttype")
