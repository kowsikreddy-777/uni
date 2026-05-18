"""add_deleted_at_to_tenant_smtp_configs

Revision ID: 170e499a46b4
Revises: ddd09f7cf08f
Create Date: 2026-04-04

"""
from alembic import op
import sqlalchemy as sa

revision = '170e499a46b4'
down_revision = 'ddd09f7cf08f'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('tenant_smtp_configs', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('tenant_smtp_configs', 'deleted_at')
