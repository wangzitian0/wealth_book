"""holdings that files print, the account that holds them, and stated prices of securities

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"


def _id(name: str = "id") -> sa.Column:
    return sa.Column(name, sa.Uuid(), primary_key=True)


def _of(name: str, table: str) -> sa.Column:
    return sa.Column(name, sa.Uuid(), sa.ForeignKey(f"{table}.id", ondelete="CASCADE"), nullable=False, index=True)


def upgrade() -> None:
    op.add_column(
        "reading_accounts", sa.Column("lists_holdings", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("reading_accounts", sa.Column("holdings_on", sa.Date()))
    op.create_table(
        "source_holdings",
        _id(),
        _of("reading_id", "readings"),
        _of("account_id", "reading_accounts"),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String()),
        sa.Column("name", sa.String()),
        sa.Column("units", sa.Numeric(23, 8)),
        sa.Column("price", sa.Numeric(23, 8)),
        sa.Column("value", sa.Numeric(19, 4)),
        sa.Column("cost", sa.Numeric(19, 4)),
        sa.Column("currency", sa.String(3)),
    )
    # Worked out again from the rows at the next rebuild of each user.
    op.execute("DELETE FROM file_accounts")
    op.add_column("file_accounts", sa.Column("reading_account_id", sa.Uuid(), nullable=False))
    op.add_column("file_accounts", sa.Column("holder_id", sa.Uuid(), nullable=False))
    op.create_table(
        "prices",
        _id(),
        _of("user_id", "users"),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("price", sa.Numeric(23, 8), nullable=False),
        sa.UniqueConstraint("user_id", "symbol", "day"),
    )


def downgrade() -> None:
    op.drop_table("prices")
    op.drop_column("file_accounts", "holder_id")
    op.drop_column("file_accounts", "reading_account_id")
    op.drop_table("source_holdings")
    op.drop_column("reading_accounts", "holdings_on")
    op.drop_column("reading_accounts", "lists_holdings")
