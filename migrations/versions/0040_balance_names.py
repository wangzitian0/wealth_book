"""The names of the balances that one account number keeps, and the balances that a later statement leaves out.

Revision ID: 0040
Revises: 0039
"""

import sqlalchemy as sa
from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("reading_accounts", sa.Column("name", sa.String(), nullable=True))
    op.add_column("reading_accounts", sa.Column("total", sa.Numeric(19, 4), nullable=True))
    op.add_column("reading_accounts", sa.Column("total_currency", sa.String(3), nullable=True))
    # Worked out again each time the books are: an empty name holds until then.
    op.add_column("file_accounts", sa.Column("name", sa.String(), nullable=False, server_default=""))
    op.alter_column("file_accounts", "name", server_default=None)
    op.create_table(
        "omitted_balances",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("balance", sa.Numeric(19, 4), nullable=False),
        sa.Column("listed_until", sa.Date(), nullable=False),
        sa.Column("statement_end", sa.Date(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("by_total", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_omitted_balances_user_id", "omitted_balances", ["user_id"])


def downgrade() -> None:
    op.drop_table("omitted_balances")
    op.drop_column("file_accounts", "name")
    op.drop_column("reading_accounts", "total_currency")
    op.drop_column("reading_accounts", "total")
    op.drop_column("reading_accounts", "name")
