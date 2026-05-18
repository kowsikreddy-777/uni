"""add hold task status

Revision ID: w2x3y4z5a6b7
Revises: v1w2x3y4z5a6
Create Date: 2026-04-03

Adds 'hold' to the task status enum (SOW + Practive parity).
"""
from alembic import op
import sqlalchemy as sa

revision = "w2x3y4z5a6b7"
down_revision = "v1w2x3y4z5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # PostgreSQL requires ALTER TYPE to add enum values
    op.execute("ALTER TYPE taskstatus ADD VALUE IF NOT EXISTS 'HOLD'")


def downgrade() -> None:
    # PostgreSQL does not support removing enum values — no-op
    pass
