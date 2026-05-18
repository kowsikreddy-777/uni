"""make industry fields optional

Revision ID: z3a4b5c6d7e8
Revises: y2z3a4b5c6d7
Create Date: 2026-04-08

Makes client_id and task_id nullable on industry-specific tables so they can
be created without requiring a linked client or task.
"""
from alembic import op
import sqlalchemy as sa

revision = 'z3a4b5c6d7e8'
down_revision = 'y2z3a4b5c6d7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # dsc_records: client_id nullable
    with op.batch_alter_table('dsc_records') as batch_op:
        batch_op.alter_column('client_id', existing_type=sa.UUID(), nullable=True)

    # itr_filings: client_id nullable
    with op.batch_alter_table('itr_filings') as batch_op:
        batch_op.alter_column('client_id', existing_type=sa.UUID(), nullable=True)

    # case_stages: task_id nullable
    with op.batch_alter_table('case_stages') as batch_op:
        batch_op.alter_column('task_id', existing_type=sa.UUID(), nullable=True)

    # board_meetings: client_id nullable
    with op.batch_alter_table('board_meetings') as batch_op:
        batch_op.alter_column('client_id', existing_type=sa.UUID(), nullable=True)

    # share_registry: client_id nullable
    with op.batch_alter_table('share_registry') as batch_op:
        batch_op.alter_column('client_id', existing_type=sa.UUID(), nullable=True)

    # milestones: client_id nullable
    with op.batch_alter_table('milestones') as batch_op:
        batch_op.alter_column('client_id', existing_type=sa.UUID(), nullable=True)

    # job_postings: add department and employment_type columns
    with op.batch_alter_table('job_postings') as batch_op:
        batch_op.add_column(sa.Column('department', sa.String(255), nullable=True))
        batch_op.add_column(sa.Column('employment_type', sa.String(50), nullable=True))

    # bug_reports: add priority column
    with op.batch_alter_table('bug_reports') as batch_op:
        batch_op.add_column(sa.Column('priority', sa.String(20), nullable=True, server_default='medium'))


def downgrade() -> None:
    # Remove added columns from bug_reports
    with op.batch_alter_table('bug_reports') as batch_op:
        batch_op.drop_column('priority')

    # Remove added columns from job_postings
    with op.batch_alter_table('job_postings') as batch_op:
        batch_op.drop_column('employment_type')
        batch_op.drop_column('department')

    # Reverse nullable changes
    with op.batch_alter_table('milestones') as batch_op:
        batch_op.alter_column('client_id', existing_type=sa.UUID(), nullable=False)

    with op.batch_alter_table('share_registry') as batch_op:
        batch_op.alter_column('client_id', existing_type=sa.UUID(), nullable=False)

    with op.batch_alter_table('board_meetings') as batch_op:
        batch_op.alter_column('client_id', existing_type=sa.UUID(), nullable=False)

    with op.batch_alter_table('case_stages') as batch_op:
        batch_op.alter_column('task_id', existing_type=sa.UUID(), nullable=False)

    with op.batch_alter_table('itr_filings') as batch_op:
        batch_op.alter_column('client_id', existing_type=sa.UUID(), nullable=False)

    with op.batch_alter_table('dsc_records') as batch_op:
        batch_op.alter_column('client_id', existing_type=sa.UUID(), nullable=False)
