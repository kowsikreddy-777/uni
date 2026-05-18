"""add tenant email/phone/gstin and user password_reset_token/device_token

Revision ID: g7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-03-24 10:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = 'g7b8c9d0e1f2'
down_revision = 'f6a7b8c9d0e1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    # Tenant org fields — guard against already-existing columns
    existing_tenant_cols = {row[0] for row in conn.execute(
        sa.text("SELECT column_name FROM information_schema.columns WHERE table_name='tenants'")
    )}
    if 'email' not in existing_tenant_cols:
        op.add_column('tenants', sa.Column('email', sa.String(255), nullable=True))
    if 'phone' not in existing_tenant_cols:
        op.add_column('tenants', sa.Column('phone', sa.String(30), nullable=True))
    if 'gstin' not in existing_tenant_cols:
        op.add_column('tenants', sa.Column('gstin', sa.String(20), nullable=True))

    # User fields — guard against already-existing columns
    existing_user_cols = {row[0] for row in conn.execute(
        sa.text("SELECT column_name FROM information_schema.columns WHERE table_name='users'")
    )}
    if 'password_reset_token' not in existing_user_cols:
        op.add_column('users', sa.Column('password_reset_token', sa.String(255), nullable=True))
    if 'device_token' not in existing_user_cols:
        op.add_column('users', sa.Column('device_token', sa.String(500), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'device_token')
    op.drop_column('users', 'password_reset_token')
    op.drop_column('tenants', 'gstin')
    op.drop_column('tenants', 'phone')
    op.drop_column('tenants', 'email')
