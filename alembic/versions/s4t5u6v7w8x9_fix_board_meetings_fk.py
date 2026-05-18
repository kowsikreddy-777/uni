"""fix board_meetings.client_id FK — add ON DELETE CASCADE

Revision ID: s4t5u6v7w8x9
Revises: r3s4t5u6v7w8
Create Date: 2026-03-25
"""
from alembic import op

revision = 's4t5u6v7w8x9'
down_revision = 'r3s4t5u6v7w8'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint('board_meetings_client_id_fkey', 'board_meetings', type_='foreignkey')
    op.create_foreign_key(
        'board_meetings_client_id_fkey',
        'board_meetings', 'clients',
        ['client_id'], ['id'],
        ondelete='CASCADE'
    )


def downgrade() -> None:
    op.drop_constraint('board_meetings_client_id_fkey', 'board_meetings', type_='foreignkey')
    op.create_foreign_key(
        'board_meetings_client_id_fkey',
        'board_meetings', 'clients',
        ['client_id'], ['id']
    )
