"""add todo task_id and unbilled index

Revision ID: q2r3s4t5u6v7
Revises: p1q2r3s4t5u6
Create Date: 2026-03-25 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = 'q2r3s4t5u6v7'
down_revision = 'p1q2r3s4t5u6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add task_id FK to todos so to-dos can be linked to a task
    op.add_column('todos', sa.Column('task_id', sa.dialects.postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_todos_task_id', 'todos', 'tasks',
        ['task_id'], ['id'], ondelete='SET NULL'
    )
    op.create_index('ix_todos_task_id', 'todos', ['task_id'])

    # Add index on tasks.is_unbilled for fast unbilled report queries
    op.create_index('ix_tasks_is_unbilled', 'tasks', ['is_unbilled'])


def downgrade() -> None:
    op.drop_index('ix_tasks_is_unbilled', table_name='tasks')
    op.drop_index('ix_todos_task_id', table_name='todos')
    op.drop_constraint('fk_todos_task_id', 'todos', type_='foreignkey')
    op.drop_column('todos', 'task_id')
