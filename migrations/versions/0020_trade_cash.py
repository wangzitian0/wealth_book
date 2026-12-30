"""the account that paid a typed trade or received its money, and the typed entry that moves it

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"


def upgrade() -> None:
    op.add_column("trades", sa.Column("cash_account_id", sa.Uuid(), nullable=True))
    op.add_column("trades", sa.Column("entry_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("trades", "entry_id")
    op.drop_column("trades", "cash_account_id")
