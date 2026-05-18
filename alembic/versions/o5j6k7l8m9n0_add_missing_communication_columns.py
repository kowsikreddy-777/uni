"""add missing communication columns

Revision ID: o5j6k7l8m9n0
Revises: n4i5j6k7l8m9
Create Date: 2026-03-25 00:04:00.000000

"""
from alembic import op

revision = 'o5j6k7l8m9n0'
down_revision = 'n4i5j6k7l8m9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE communication_logs ADD COLUMN IF NOT EXISTS delivery_status VARCHAR(50)")


def downgrade() -> None:
    op.execute("ALTER TABLE communication_logs DROP COLUMN IF EXISTS delivery_status")
