"""add_global_template_and_industry_config

Revision ID: 5f3cd4f915b2
Revises: 89a5997be205
Create Date: 2026-04-15 00:09:48.441532

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '5f3cd4f915b2'
down_revision: Union[str, None] = '89a5997be205'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'global_templates',
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('subject', sa.String(length=500), nullable=True),
        sa.Column('sender_name', sa.String(length=200), nullable=True),
        sa.Column('body', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('is_deleted', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_global_templates_id', 'global_templates', ['id'], unique=False)
    op.create_index('ix_global_templates_channel', 'global_templates', ['channel'], unique=False)
    op.create_index('ix_global_templates_is_deleted', 'global_templates', ['is_deleted'], unique=False)

    op.create_table(
        'global_industry_configs',
        sa.Column('vertical', sa.String(length=100), nullable=False, server_default='CA Firm'),
        sa.Column('auto_provision', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('compliance_templates', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('is_deleted', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_global_industry_configs_id', 'global_industry_configs', ['id'], unique=False)
    op.create_index('ix_global_industry_configs_is_deleted', 'global_industry_configs', ['is_deleted'], unique=False)

    # Add deleted_at to global_broadcasts and webhook_logs if missing
    op.add_column('global_broadcasts', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('webhook_logs', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('coupons', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('coupon_redemptions', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_index('ix_global_industry_configs_is_deleted', table_name='global_industry_configs')
    op.drop_index('ix_global_industry_configs_id', table_name='global_industry_configs')
    op.drop_table('global_industry_configs')

    op.drop_index('ix_global_templates_is_deleted', table_name='global_templates')
    op.drop_index('ix_global_templates_channel', table_name='global_templates')
    op.drop_index('ix_global_templates_id', table_name='global_templates')
    op.drop_table('global_templates')

    op.drop_column('global_broadcasts', 'deleted_at')
    op.drop_column('webhook_logs', 'deleted_at')
    op.drop_column('coupons', 'deleted_at')
    op.drop_column('coupon_redemptions', 'deleted_at')
