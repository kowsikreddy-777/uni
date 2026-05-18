"""fix model integrity: JSON columns, new billing/smtp columns, smtp configs table

Revision ID: t5u6v7w8x9y0
Revises: s4t5u6v7w8x9
Create Date: 2026-03-25

Changes:
- contracts.services_included: TEXT → JSONB
- whatsapp_templates.variables: TEXT → JSONB
- email_templates.variables: TEXT → JSONB
- payment_reminder_configs: add template_subject, template_body columns
- tenant_smtp_configs: create table (TenantSMTPConfig model)
- tenant_smtp_configs.port: Integer (was String in old schema if table existed)
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 't5u6v7w8x9y0'
down_revision = 's4t5u6v7w8x9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── 1. contracts.services_included: TEXT → JSONB ──────────────────────────
    op.execute("""
        ALTER TABLE contracts
        ALTER COLUMN services_included TYPE JSONB
        USING CASE
            WHEN services_included IS NULL THEN NULL
            WHEN services_included ~ '^\\s*\\[' THEN services_included::jsonb
            ELSE to_jsonb(ARRAY[services_included])
        END
    """)

    # ── 2. whatsapp_templates.variables: TEXT → JSONB ─────────────────────────
    op.execute("""
        ALTER TABLE whatsapp_templates
        ALTER COLUMN variables TYPE JSONB
        USING CASE
            WHEN variables IS NULL THEN NULL
            WHEN variables ~ '^\\s*\\[' THEN variables::jsonb
            ELSE to_jsonb(ARRAY[variables])
        END
    """)

    # ── 3. email_templates.variables: TEXT → JSONB ────────────────────────────
    op.execute("""
        ALTER TABLE email_templates
        ALTER COLUMN variables TYPE JSONB
        USING CASE
            WHEN variables IS NULL THEN NULL
            WHEN variables ~ '^\\s*\\[' THEN variables::jsonb
            ELSE to_jsonb(ARRAY[variables])
        END
    """)

    # ── 4. payment_reminder_configs: add template_subject + template_body ─────
    op.add_column('payment_reminder_configs',
        sa.Column('template_subject', sa.String(500), nullable=True))
    op.add_column('payment_reminder_configs',
        sa.Column('template_body', sa.Text(), nullable=True))

    # ── 5. tenant_smtp_configs table ──────────────────────────────────────────
    # Create only if it doesn't already exist
    op.execute("""
        CREATE TABLE IF NOT EXISTS tenant_smtp_configs (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            host        VARCHAR(255) NOT NULL,
            port        INTEGER NOT NULL DEFAULT 587,
            username    VARCHAR(255) NOT NULL,
            password_encrypted TEXT,
            use_tls     BOOLEAN NOT NULL DEFAULT TRUE,
            from_email  VARCHAR(255),
            from_name   VARCHAR(255),
            is_verified BOOLEAN NOT NULL DEFAULT FALSE,
            is_deleted  BOOLEAN NOT NULL DEFAULT FALSE,
            deleted_at  TIMESTAMPTZ,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (tenant_id)
        )
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_tenant_smtp_configs_tenant_id
        ON tenant_smtp_configs (tenant_id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_tenant_smtp_configs_is_deleted
        ON tenant_smtp_configs (is_deleted)
    """)


def downgrade() -> None:
    # Reverse JSON casts
    op.execute("ALTER TABLE contracts ALTER COLUMN services_included TYPE TEXT USING services_included::text")
    op.execute("ALTER TABLE whatsapp_templates ALTER COLUMN variables TYPE TEXT USING variables::text")
    op.execute("ALTER TABLE email_templates ALTER COLUMN variables TYPE TEXT USING variables::text")

    # Drop added columns
    op.drop_column('payment_reminder_configs', 'template_subject')
    op.drop_column('payment_reminder_configs', 'template_body')

    # Drop smtp configs table
    op.drop_table('tenant_smtp_configs')
