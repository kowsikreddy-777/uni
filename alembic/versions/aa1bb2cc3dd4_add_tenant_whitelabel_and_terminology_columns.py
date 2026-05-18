"""add tenant whitelabel and terminology columns

Revision ID: aa1bb2cc3dd4
Revises: z3a4b5c6d7e8
Create Date: 2026-04-12
"""
from alembic import op
import sqlalchemy as sa

revision = 'aa1bb2cc3dd4'
down_revision = 'z3a4b5c6d7e8'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # White-label branding extras
    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS secondary_color VARCHAR(10)")
    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS favicon_url VARCHAR(500)")
    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS app_name VARCHAR(255)")
    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS support_email VARCHAR(255)")
    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS support_phone VARCHAR(30)")
    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS footer_text VARCHAR(500)")
    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS hide_powered_by BOOLEAN NOT NULL DEFAULT false")
    # Industry terminology overrides
    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS terminology_overrides TEXT")
    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS extra_config TEXT")


def downgrade() -> None:
    for col in [
        "secondary_color", "favicon_url", "app_name", "support_email",
        "support_phone", "footer_text", "hide_powered_by",
        "terminology_overrides", "extra_config",
    ]:
        op.execute(f"ALTER TABLE tenants DROP COLUMN IF EXISTS {col}")
