"""add_deleted_at_to_task_templates

Revision ID: e5a32f6daf1b
Revises: 21f7411078b0
Create Date: 2026-03-25 15:21:28.387189

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5a32f6daf1b'
down_revision: Union[str, None] = '21f7411078b0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('task_templates', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('task_templates', 'deleted_at')
