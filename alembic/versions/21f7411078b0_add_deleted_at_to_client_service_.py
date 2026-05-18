"""add_deleted_at_to_client_service_packages

Revision ID: 21f7411078b0
Revises: c63688400a72
Create Date: 2026-03-25 15:20:45.638508

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '21f7411078b0'
down_revision: Union[str, None] = 'c63688400a72'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('client_service_packages', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('client_service_packages', 'deleted_at')
