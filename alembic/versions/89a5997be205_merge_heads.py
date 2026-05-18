"""merge_heads

Revision ID: 89a5997be205
Revises: 0ddca0706c1a, aa1bb2cc3dd4
Create Date: 2026-04-15 00:08:34.251769

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '89a5997be205'
down_revision: Union[str, None] = ('0ddca0706c1a', 'aa1bb2cc3dd4')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
