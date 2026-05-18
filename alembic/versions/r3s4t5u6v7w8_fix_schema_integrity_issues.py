"""fix schema integrity issues — 6 findings from deep analysis

Fixes:
  1. refresh_tokens — add tenant_id column (indirect scoping gap)
  2. users — add CHECK constraint: email IS NOT NULL OR phone IS NOT NULL
  3. clients.portal_user_id + assigned_to — add ON DELETE SET NULL
  4. invoice_line_items.task_id — add ON DELETE SET NULL
  5. tenants.max_users — change type from String to Integer

Revision ID: r3s4t5u6v7w8
Revises: q2r3s4t5u6v7
Create Date: 2026-03-25
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = 'r3s4t5u6v7w8'
down_revision = 'q2r3s4t5u6v7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Issue 1: refresh_tokens.tenant_id ────────────────────────────────────
    op.add_column(
        'refresh_tokens',
        sa.Column('tenant_id', UUID(as_uuid=True),
                  sa.ForeignKey('tenants.id', ondelete='CASCADE'),
                  nullable=True, index=True)
    )
    # Backfill tenant_id from the user's tenant
    op.execute("""
        UPDATE refresh_tokens rt
        SET tenant_id = u.tenant_id
        FROM users u
        WHERE rt.user_id = u.id
    """)

    # ── Issue 2: users — CHECK email OR phone not null ────────────────────────
    op.create_check_constraint(
        'ck_users_email_or_phone',
        'users',
        'email IS NOT NULL OR phone IS NOT NULL'
    )

    # ── Issue 3: clients.portal_user_id — add ON DELETE SET NULL ─────────────
    # Drop existing FK (no action), recreate with SET NULL
    op.drop_constraint('clients_portal_user_id_fkey', 'clients', type_='foreignkey')
    op.create_foreign_key(
        'clients_portal_user_id_fkey',
        'clients', 'users',
        ['portal_user_id'], ['id'],
        ondelete='SET NULL'
    )

    # clients.assigned_to — add ON DELETE SET NULL
    op.drop_constraint('clients_assigned_to_fkey', 'clients', type_='foreignkey')
    op.create_foreign_key(
        'clients_assigned_to_fkey',
        'clients', 'users',
        ['assigned_to'], ['id'],
        ondelete='SET NULL'
    )

    # ── Issue 4: invoice_line_items.task_id — add ON DELETE SET NULL ──────────
    op.drop_constraint('invoice_line_items_task_id_fkey', 'invoice_line_items', type_='foreignkey')
    op.create_foreign_key(
        'invoice_line_items_task_id_fkey',
        'invoice_line_items', 'tasks',
        ['task_id'], ['id'],
        ondelete='SET NULL'
    )

    # ── Issue 5: tenants.max_users String → Integer ───────────────────────────
    op.execute("ALTER TABLE tenants ALTER COLUMN max_users TYPE INTEGER USING max_users::integer")


def downgrade() -> None:
    # Revert max_users to String
    op.execute("ALTER TABLE tenants ALTER COLUMN max_users TYPE VARCHAR(10) USING max_users::varchar")

    # Revert invoice_line_items FK
    op.drop_constraint('invoice_line_items_task_id_fkey', 'invoice_line_items', type_='foreignkey')
    op.create_foreign_key(
        'invoice_line_items_task_id_fkey',
        'invoice_line_items', 'tasks',
        ['task_id'], ['id']
    )

    # Revert clients FKs
    op.drop_constraint('clients_assigned_to_fkey', 'clients', type_='foreignkey')
    op.create_foreign_key(
        'clients_assigned_to_fkey',
        'clients', 'users',
        ['assigned_to'], ['id']
    )
    op.drop_constraint('clients_portal_user_id_fkey', 'clients', type_='foreignkey')
    op.create_foreign_key(
        'clients_portal_user_id_fkey',
        'clients', 'users',
        ['portal_user_id'], ['id']
    )

    # Revert CHECK constraint
    op.drop_constraint('ck_users_email_or_phone', 'users', type_='check')

    # Revert refresh_tokens
    op.drop_column('refresh_tokens', 'tenant_id')
