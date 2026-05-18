"""add_missing_deleted_at_columns

Revision ID: e36ddbf8e5cc
Revises: e5a32f6daf1b
Create Date: 2026-03-25 15:22:08.389003

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e36ddbf8e5cc'
down_revision: Union[str, None] = 'e5a32f6daf1b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add deleted_at to todos table
    op.add_column('todos', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
    
    # Add deleted_at to proformas table
    op.add_column('proformas', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('todos', 'deleted_at')
    op.drop_column('proformas', 'deleted_at')
