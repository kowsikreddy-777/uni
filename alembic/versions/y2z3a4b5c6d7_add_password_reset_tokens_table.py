"""add password_reset_tokens table and drop password_reset_token from users

Revision ID: y2z3a4b5c6d7
Revises: x1y2z3a4b5c6
Create Date: 2026-04-05

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'y2z3a4b5c6d7'
down_revision = 'x1y2z3a4b5c6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create dedicated password_reset_tokens table (skip if already exists)
    conn = op.get_bind()
    table_exists = conn.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name='password_reset_tokens')"
    )).scalar()

    if not table_exists:
        op.create_table(
            'password_reset_tokens',
            sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column('user_id', postgresql.UUID(as_uuid=True),
                      sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
            sa.Column('token_hash', sa.String(255), nullable=False, unique=True, index=True),
            sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('is_used', sa.Boolean(), nullable=False, server_default='false'),
            sa.Column('is_deleted', sa.Boolean(), nullable=False, server_default='false', index=True),
            sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                      server_default=sa.text('now()')),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False,
                      server_default=sa.text('now()')),
        )

    # Drop the old password_reset_token column from users (if it exists)
    col_exists = conn.execute(sa.text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='users' AND column_name='password_reset_token'"
    )).fetchone()
    if col_exists:
        op.drop_column('users', 'password_reset_token')


def downgrade() -> None:
    op.drop_table('password_reset_tokens')
    op.add_column('users', sa.Column('password_reset_token', sa.String(255), nullable=True))
