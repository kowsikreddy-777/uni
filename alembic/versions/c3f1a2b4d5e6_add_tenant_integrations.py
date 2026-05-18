"""add tenant_integrations table

Revision ID: c3f1a2b4d5e6
Revises: ba386996adbc
Create Date: 2026-03-23 10:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'c3f1a2b4d5e6'
down_revision = 'ba386996adbc'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'tenant_integrations',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('category', sa.String(50), nullable=False),
        sa.Column('is_connected', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('access_token', sa.Text(), nullable=True),
        sa.Column('refresh_token', sa.Text(), nullable=True),
        sa.Column('api_key', sa.Text(), nullable=True),
        sa.Column('api_secret', sa.Text(), nullable=True),
        sa.Column('webhook_secret', sa.Text(), nullable=True),
        sa.Column('extra_config', sa.Text(), nullable=True),
        sa.Column('last_synced_at', sa.String(50), nullable=True),
        sa.Column('sync_error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('is_deleted', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'name', name='uq_tenant_integration_name'),
    )
    op.create_index('ix_tenant_integrations_id', 'tenant_integrations', ['id'])
    op.create_index('ix_tenant_integrations_tenant_id', 'tenant_integrations', ['tenant_id'])
    op.create_index('ix_tenant_integrations_name', 'tenant_integrations', ['name'])
    op.create_index('ix_tenant_integrations_is_deleted', 'tenant_integrations', ['is_deleted'])


def downgrade() -> None:
    op.drop_table('tenant_integrations')
