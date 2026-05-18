"""add 100pct completion tables

Revision ID: i9d0e1f2g3h4
Revises: h8c9d0e1f2g3
Create Date: 2026-03-24

New tables:
- email_templates
- unsubscribe_list
- credential_shares
- tenant_smtp_configs
- delivery_status column on communication_logs
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'i9d0e1f2g3h4'
down_revision = 'h8c9d0e1f2g3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── email_templates ───────────────────────────────────────────────────────
    op.create_table(
        'email_templates',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id'), nullable=False, index=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('subject', sa.String(500), nullable=False),
        sa.Column('html_body', sa.Text, nullable=False),
        sa.Column('template_type', sa.String(100), nullable=False, server_default='custom'),
        sa.Column('variables', sa.Text, nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('is_deleted', sa.Boolean, nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    )

    # ── unsubscribe_list ──────────────────────────────────────────────────────
    op.create_table(
        'unsubscribe_list',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('email', sa.String(255), nullable=True, index=True),
        sa.Column('phone', sa.String(50), nullable=True, index=True),
        sa.Column('source', sa.String(100), nullable=False, server_default='manual'),
        sa.Column('is_deleted', sa.Boolean, nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    )

    # ── credential_shares ─────────────────────────────────────────────────────
    op.create_table(
        'credential_shares',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id'), nullable=False, index=True),
        sa.Column('credential_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('credential_vault.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('shared_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('can_reveal', sa.Boolean, nullable=False, server_default='false'),
        sa.Column('expires_at', sa.String(50), nullable=True),
        sa.Column('is_deleted', sa.Boolean, nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    )

    # ── tenant_smtp_configs ───────────────────────────────────────────────────
    op.create_table(
        'tenant_smtp_configs',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False, unique=True, index=True),
        sa.Column('host', sa.String(255), nullable=False),
        sa.Column('port', sa.String(10), nullable=False, server_default='587'),
        sa.Column('username', sa.String(255), nullable=False),
        sa.Column('password_encrypted', sa.Text, nullable=True),
        sa.Column('use_tls', sa.Boolean, nullable=False, server_default='true'),
        sa.Column('from_email', sa.String(255), nullable=True),
        sa.Column('from_name', sa.String(255), nullable=True),
        sa.Column('is_verified', sa.Boolean, nullable=False, server_default='false'),
        sa.Column('is_deleted', sa.Boolean, nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    )

    # ── delivery_status column on communication_logs ──────────────────────────
    op.add_column('communication_logs', sa.Column('delivery_status', sa.String(50), nullable=True))

    # ── GIN indexes for full-text search ──────────────────────────────────────
    # These speed up the tsvector queries in search.py
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_clients_fts
        ON clients USING gin(to_tsvector('english', coalesce(display_name,'') || ' ' || coalesce(email,'')))
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_tasks_fts
        ON tasks USING gin(to_tsvector('english', coalesce(title,'') || ' ' || coalesce(description,'')))
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_invoices_fts
        ON invoices USING gin(to_tsvector('english', coalesce(invoice_number,'') || ' ' || coalesce(notes,'')))
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_contracts_fts
        ON contracts USING gin(to_tsvector('english', coalesce(title,'') || ' ' || coalesce(contract_number,'')))
    """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_contracts_fts")
    op.execute("DROP INDEX IF EXISTS idx_invoices_fts")
    op.execute("DROP INDEX IF EXISTS idx_tasks_fts")
    op.execute("DROP INDEX IF EXISTS idx_clients_fts")
    op.drop_column('communication_logs', 'delivery_status')
    op.drop_table('tenant_smtp_configs')
    op.drop_table('credential_shares')
    op.drop_table('unsubscribe_list')
    op.drop_table('email_templates')
