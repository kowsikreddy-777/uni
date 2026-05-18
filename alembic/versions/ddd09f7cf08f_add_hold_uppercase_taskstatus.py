"""add_HOLD_uppercase_taskstatus

Revision ID: ddd09f7cf08f
Revises: w2x3y4z5a6b7
Create Date: 2026-04-04 01:54:30.730823

Adds 'HOLD' (uppercase) to the taskstatus enum to match the rest of the enum values.
"""
from alembic import op

revision = 'ddd09f7cf08f'
down_revision = 'w2x3y4z5a6b7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE taskstatus ADD VALUE IF NOT EXISTS 'HOLD'")


def downgrade() -> None:
    pass
