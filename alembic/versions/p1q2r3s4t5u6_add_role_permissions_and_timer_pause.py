"""add role permissions column and timer pause support

Revision ID: p1q2r3s4t5u6
Revises: o5j6k7l8m9n0
Create Date: 2026-03-25 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = 'p1q2r3s4t5u6'
down_revision = 'o5j6k7l8m9n0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Granular RBAC: add permissions JSONB and is_system flag to roles
    op.execute("ALTER TABLE roles ADD COLUMN IF NOT EXISTS permissions JSONB")
    op.execute("ALTER TABLE roles ADD COLUMN IF NOT EXISTS is_system BOOLEAN NOT NULL DEFAULT FALSE")

    # Seed is_system=true for the 5 built-in role names
    op.execute("""
        UPDATE roles
        SET is_system = TRUE
        WHERE name IN ('super_admin', 'admin', 'manager', 'employee', 'client')
    """)

    # Timer pause: the paused enum value already exists in TimerStatus model.
    # Ensure the DB enum type includes 'paused' (safe no-op if already present).
    op.execute("ALTER TYPE timerstatus ADD VALUE IF NOT EXISTS 'paused'")


def downgrade() -> None:
    op.execute("ALTER TABLE roles DROP COLUMN IF EXISTS permissions")
    op.execute("ALTER TABLE roles DROP COLUMN IF EXISTS is_system")
    # Note: removing an enum value from PostgreSQL requires recreating the type.
    # Skipping downgrade for enum value to avoid data loss risk.
