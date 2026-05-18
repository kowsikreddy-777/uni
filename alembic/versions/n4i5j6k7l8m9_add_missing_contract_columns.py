"""add missing contract columns

Revision ID: n4i5j6k7l8m9
Revises: m3h4i5j6k7l8
Create Date: 2026-03-25 00:03:00.000000

"""
from alembic import op

revision = 'n4i5j6k7l8m9'
down_revision = 'm3h4i5j6k7l8'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create the billingfrequency enum type if it doesn't exist
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE billingfrequency AS ENUM (
                'monthly', 'quarterly', 'half_yearly', 'yearly', 'one_time'
            );
        EXCEPTION
            WHEN duplicate_object THEN null;
        END $$;
    """)
    op.execute("ALTER TABLE contracts ADD COLUMN IF NOT EXISTS billing_frequency billingfrequency")
    op.execute("ALTER TABLE contracts ADD COLUMN IF NOT EXISTS services_included TEXT")


def downgrade() -> None:
    op.execute("ALTER TABLE contracts DROP COLUMN IF EXISTS services_included")
    op.execute("ALTER TABLE contracts DROP COLUMN IF EXISTS billing_frequency")
