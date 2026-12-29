"""the accounts of a reading: the last four of each number, its institution, and whether it is a card

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"

_NAMING = ("source_rows", "printed_balances")  # each of their rows is of one account


def upgrade() -> None:
    op.create_table(
        "reading_accounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "reading_id", sa.Uuid(), sa.ForeignKey("readings.id", ondelete="CASCADE"), nullable=False, index=True
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("number", sa.String(4)),
        sa.Column("institution", sa.String()),
        sa.Column("card", sa.Boolean(), nullable=False),
    )
    # Each reading so far is of one account. Of its number only the last four stay.
    op.execute(
        "INSERT INTO reading_accounts (id, reading_id, position, number, card) "
        "SELECT id, id, 1, NULLIF(RIGHT(REGEXP_REPLACE(account, '[^A-Za-z0-9]', '', 'g'), 4), ''), false FROM readings"
    )
    for table in _NAMING:
        op.add_column(table, sa.Column("account_id", sa.Uuid()))
        op.execute(f"UPDATE {table} SET account_id = reading_id")
        op.alter_column(table, "account_id", nullable=False)
        op.create_foreign_key(
            f"{table}_account_id_fkey", table, "reading_accounts", ["account_id"], ["id"], ondelete="CASCADE"
        )
        op.create_index(f"ix_{table}_account_id", table, ["account_id"])
    op.drop_column("readings", "account")


def downgrade() -> None:
    op.add_column("readings", sa.Column("account", sa.String()))
    op.execute(
        "UPDATE readings SET account = a.number FROM reading_accounts a WHERE a.reading_id = readings.id "
        "AND a.position = 1"
    )
    for table in _NAMING:
        op.drop_column(table, "account_id")
    op.drop_table("reading_accounts")
