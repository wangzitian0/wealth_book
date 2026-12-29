"""what a person types: entries of the journal and words on accounts; what the books keep of them

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"


def _id(name: str = "id") -> sa.Column:
    return sa.Column(name, sa.Uuid(), primary_key=True)


def _of(name: str, table: str) -> sa.Column:
    return sa.Column(name, sa.Uuid(), sa.ForeignKey(f"{table}.id", ondelete="CASCADE"), nullable=False, index=True)


def upgrade() -> None:
    op.create_table(
        "typed_entries",
        _id(),
        _of("user_id", "users"),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("memo", sa.String(), nullable=False),
        sa.Column("base_currency", sa.String(3), nullable=False),
        sa.Column("void_reason", sa.String()),
    )
    op.create_table(
        "typed_lines",
        _id(),
        _of("entry_id", "typed_entries"),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("direction", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(19, 4), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("rate", sa.Numeric(19, 6)),
    )
    op.create_table(
        "account_words",
        _id(),
        _of("user_id", "users"),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("made", sa.Boolean(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("known_as", sa.String(), nullable=False),
        sa.Column("name", sa.String()),
        sa.Column("nature", sa.String()),
        sa.Column("category", sa.String()),
        sa.Column("kind", sa.String()),
        sa.Column("parent_id", sa.Uuid()),
        sa.Column("file_id", sa.Uuid()),
        sa.UniqueConstraint("user_id", "account_id"),
    )
    op.add_column("journal_entries", sa.Column("typed", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("accounts", sa.Column("category", sa.String()))
    op.add_column("accounts", sa.Column("parent_id", sa.Uuid()))
    op.add_column("resolutions", sa.Column("typed_id", sa.Uuid()))


def downgrade() -> None:
    op.drop_column("resolutions", "typed_id")
    op.drop_column("accounts", "parent_id")
    op.drop_column("accounts", "category")
    op.drop_column("journal_entries", "typed")
    for table in ("account_words", "typed_lines", "typed_entries"):
        op.drop_table(table)
