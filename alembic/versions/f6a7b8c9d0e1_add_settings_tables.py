"""add user_settings, security_logs, tenant org fields

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-03-23
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'f6a7b8c9d0e1'
down_revision = 'e5f6a7b8c9d0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add org contact fields to tenants
    op.add_column('tenants', sa.Column('address',       sa.Text,         nullable=True))
    op.add_column('tenants', sa.Column('contact_email', sa.String(255),  nullable=True))
    op.add_column('tenants', sa.Column('contact_phone', sa.String(30),   nullable=True))

    # user_settings
    op.create_table(
        'user_settings',
        sa.Column('id',                    postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id',               postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, unique=True, index=True),
        sa.Column('notifications_enabled', sa.Boolean, nullable=False, server_default='true'),
        sa.Column('email_notifications',   sa.Boolean, nullable=False, server_default='true'),
        sa.Column('push_notifications',    sa.Boolean, nullable=False, server_default='true'),
        sa.Column('task_alerts',           sa.Boolean, nullable=False, server_default='true'),
        sa.Column('invoice_alerts',        sa.Boolean, nullable=False, server_default='true'),
        sa.Column('compliance_reminders',  sa.Boolean, nullable=False, server_default='true'),
        sa.Column('leave_alerts',          sa.Boolean, nullable=False, server_default='true'),
        sa.Column('dark_mode',             sa.Boolean, nullable=False, server_default='false'),
        sa.Column('language',              sa.String(10), nullable=False, server_default='en'),
        sa.Column('timezone',              sa.String(50), nullable=False, server_default='Asia/Kolkata'),
        sa.Column('is_deleted',            sa.Boolean, nullable=False, server_default='false'),
        sa.Column('deleted_at',            sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at',            sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at',            sa.DateTime(timezone=True), nullable=False),
    )

    # security_logs
    op.create_table(
        'security_logs',
        sa.Column('id',         postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id',    postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('action',     sa.String(100), nullable=False),
        sa.Column('ip_address', sa.String(50),  nullable=True),
        sa.Column('user_agent', sa.Text,        nullable=True),
        sa.Column('status',     sa.String(20),  nullable=False, server_default='success'),
        sa.Column('detail',     sa.Text,        nullable=True),
        sa.Column('is_deleted', sa.Boolean,     nullable=False, server_default='false'),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_security_logs_user_id', 'security_logs', ['user_id'])


def downgrade() -> None:
    op.drop_table('security_logs')
    op.drop_table('user_settings')
    op.drop_column('tenants', 'contact_phone')
    op.drop_column('tenants', 'contact_email')
    op.drop_column('tenants', 'address')
