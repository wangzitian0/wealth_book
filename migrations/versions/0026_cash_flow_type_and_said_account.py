"""what a person said the cash of a typed line was, and the account that they made and say a file is of

Revision ID: 0026
Revises: 0024
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"


def upgrade() -> None:
    op.add_column("typed_lines", sa.Column("cash_flow_type", sa.String(), nullable=True))
    op.add_column("journal_lines", sa.Column("cash_flow_type", sa.String(), nullable=True))
    op.add_column("files", sa.Column("said_account", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("files", "said_account")
    op.drop_column("journal_lines", "cash_flow_type")
    op.drop_column("typed_lines", "cash_flow_type")
