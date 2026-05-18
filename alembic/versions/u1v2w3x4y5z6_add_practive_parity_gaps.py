"""add practive parity gaps: file_number, client_group on clients

Revision ID: u1v2w3x4y5z6
Revises: t5u6v7w8x9y0
Create Date: 2026-04-03

Adds:
  - clients.file_number   (CA file number, e.g. "CA-0042")
  - clients.client_group  (filing group, e.g. "GST Group", "ITR Group")
"""
from alembic import op
import sqlalchemy as sa

revision = "u1v2w3x4y5z6"
down_revision = "e36ddbf8e5cc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clients", sa.Column("file_number",  sa.String(50),  nullable=True))
    op.add_column("clients", sa.Column("client_group", sa.String(100), nullable=True))
    op.create_index("ix_clients_file_number",  "clients", ["file_number"])
    op.create_index("ix_clients_client_group", "clients", ["client_group"])
    # SMS credits on tenants (1000 free on signup, Practive parity)
    op.add_column("tenants", sa.Column("sms_credits", sa.Integer(), nullable=False, server_default="1000"))


def downgrade() -> None:
    op.drop_column("tenants", "sms_credits")
    op.drop_index("ix_clients_client_group", table_name="clients")
    op.drop_index("ix_clients_file_number",  table_name="clients")
    op.drop_column("clients", "client_group")
    op.drop_column("clients", "file_number")
