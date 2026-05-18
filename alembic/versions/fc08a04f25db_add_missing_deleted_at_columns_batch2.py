"""add_missing_deleted_at_columns_batch2

Revision ID: fc08a04f25db
Revises: 170e499a46b4
Create Date: 2026-04-04

Adds deleted_at column to all tables that have the TenantMixin/BaseModel
but were created before deleted_at was added to the base.
"""
from alembic import op
import sqlalchemy as sa

revision = 'fc08a04f25db'
down_revision = '170e499a46b4'
branch_labels = None
depends_on = None

# Tables confirmed missing deleted_at from autogenerate detection + runtime errors
TABLES = [
    'tenant_websites',
    'billing_entities',
    'chat_messages',
    'client_activity_logs',
    'credential_shares',
    'document_versions',
    'email_templates',
    'payment_reminder_configs',
    'task_audit_logs',
    'task_custom_field_values',
    'task_custom_fields',
    'tenant_smtp_configs',  # already added but IF NOT EXISTS handles it
    'unsubscribe_list',
    'whatsapp_templates',
]


def upgrade() -> None:
    conn = op.get_bind()
    for table in TABLES:
        conn.execute(sa.text(
            f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP WITH TIME ZONE"
        ))


def downgrade() -> None:
    for table in TABLES:
        try:
            op.drop_column(table, 'deleted_at')
        except Exception:
            pass
