"""add missing task columns

Revision ID: m3h4i5j6k7l8
Revises: l2g3h4i5j6k7
Create Date: 2026-03-25 00:02:00.000000

"""
from alembic import op

revision = 'm3h4i5j6k7l8'
down_revision = 'l2g3h4i5j6k7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS target_date TIMESTAMPTZ")
    op.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS is_unbilled BOOLEAN NOT NULL DEFAULT false")
    op.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS reviewer_id UUID REFERENCES users(id) ON DELETE SET NULL")
    op.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS is_verified BOOLEAN NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE tasks DROP COLUMN IF EXISTS is_verified")
    op.execute("ALTER TABLE tasks DROP COLUMN IF EXISTS reviewer_id")
    op.execute("ALTER TABLE tasks DROP COLUMN IF EXISTS is_unbilled")
    op.execute("ALTER TABLE tasks DROP COLUMN IF EXISTS target_date")
