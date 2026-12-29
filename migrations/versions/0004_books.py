"""the ledger, the books and the exchange rates

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def _id(name: str = "id") -> sa.Column:
    return sa.Column(name, sa.Uuid(), primary_key=True)


def _user() -> sa.Column:
    return sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)


def _of(name: str, table: str) -> sa.Column:
    return sa.Column(name, sa.Uuid(), sa.ForeignKey(f"{table}.id", ondelete="CASCADE"), nullable=False, index=True)


def upgrade() -> None:
    op.create_table(
        "accounts",
        _id(),
        _user(),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("nature", sa.String()),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "journal_entries",
        _id(),
        _user(),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("memo", sa.String(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("base_currency", sa.String(3), nullable=False),
        sa.Column("gap_from", sa.Date()),
        sa.Column("gap_to", sa.Date()),
    )
    op.create_table(
        "journal_lines",
        _id(),
        _of("entry_id", "journal_entries"),
        sa.Column("position", sa.Integer(), nullable=False),
        _of("account_id", "accounts"),
        sa.Column("direction", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(19, 4), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("rate", sa.Numeric(19, 6)),
        sa.Column("category", sa.String()),
    )
    op.create_table(
        "resolutions",
        sa.Column("row_id", sa.Uuid(), sa.ForeignKey("source_rows.id", ondelete="CASCADE"), primary_key=True),
        _user(),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("other_event_id", sa.Uuid()),
        sa.Column("reason", sa.String(), nullable=False),
    )
    op.create_table(
        "file_accounts",
        _id(),
        _user(),
        _of("file_id", "files"),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("how", sa.String(), nullable=False),
    )
    op.create_table(
        "judgements",
        _id(),
        _user(),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("by_person", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("user_id", "subject"),
    )
    op.create_table(
        "booked_files",
        sa.Column("file_id", sa.Uuid(), sa.ForeignKey("files.id", ondelete="CASCADE"), primary_key=True),
        _user(),
    )
    op.create_table(
        "exchange_rates",
        _id(),
        _user(),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("quote", sa.String(3), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("rate", sa.Numeric(19, 6), nullable=False),
        sa.UniqueConstraint("user_id", "currency", "quote", "day"),
    )


def downgrade() -> None:
    for table in (
        "exchange_rates",
        "booked_files",
        "judgements",
        "file_accounts",
        "resolutions",
        "journal_lines",
        "journal_entries",
        "accounts",
    ):
        op.drop_table(table)
