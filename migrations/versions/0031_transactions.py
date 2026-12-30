"""transactions with versions, evidence and audits in the place of journal entries that were replaced as a whole

Revision ID: 0031
Revises: 0030
"""

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"


def _owned() -> sa.Column:
    return sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def _version() -> sa.Column:
    return sa.Column(
        "version_id", sa.Uuid(), sa.ForeignKey("transaction_versions.id", ondelete="CASCADE"), nullable=False
    )


def _lines(*head: sa.Column) -> list[sa.Column]:
    """The columns of a line, after what it is a line of."""
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        *head,
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("direction", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(19, 4), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("rate", sa.Numeric(19, 6)),
        sa.Column("category", sa.String()),
        sa.Column("cash_flow_type", sa.String()),
    ]


def upgrade() -> None:
    op.add_column("accounts", sa.Column("listed", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.alter_column("accounts", "listed", server_default=None)

    op.create_table(
        "audits",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _owned(),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cause", sa.String(), nullable=False),
    )
    op.create_index("ix_audits_user_id", "audits", ["user_id"])
    op.create_table(
        "transactions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _owned(),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_transactions_user_id", "transactions", ["user_id"])
    op.create_table(
        "transaction_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _owned(),
        sa.Column("transaction_id", sa.Uuid(), sa.ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("audit_id", sa.Uuid(), sa.ForeignKey("audits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("derived_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("memo", sa.String(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("base_currency", sa.String(3), nullable=False),
        sa.Column("gap_from", sa.Date()),
        sa.Column("gap_to", sa.Date()),
        sa.Column("typed", sa.Boolean(), nullable=False),
        sa.Column("gone", sa.Boolean(), nullable=False),
        sa.Column("successor_id", sa.Uuid()),
        sa.UniqueConstraint("transaction_id", "number"),
    )
    op.create_index("ix_transaction_versions_user_id", "transaction_versions", ["user_id"])
    op.create_index("ix_transaction_versions_transaction_id", "transaction_versions", ["transaction_id"])
    op.create_table(
        "transaction_evidence",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _version(),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("money_in", sa.Boolean(), nullable=False),
        sa.Column("amount", sa.Numeric(19, 4), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("row_id", sa.Uuid()),
        sa.Column("position", sa.Integer()),
        sa.Column("counted", sa.Boolean(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
    )
    op.create_index("ix_transaction_evidence_version_id", "transaction_evidence", ["version_id"])

    op.add_column("resolutions", sa.Column("transaction_id", sa.Uuid()))
    op.execute("UPDATE resolutions SET transaction_id = coalesce(typed_id, event_id)")
    op.alter_column("resolutions", "transaction_id", nullable=False)

    op.rename_table("journal_lines", "journal_lines_0030")
    op.execute("ALTER INDEX ix_journal_lines_entry_id RENAME TO ix_journal_lines_0030_entry_id")
    op.execute("ALTER INDEX ix_journal_lines_account_id RENAME TO ix_journal_lines_0030_account_id")
    op.execute("ALTER TABLE journal_lines_0030 RENAME CONSTRAINT journal_lines_pkey TO journal_lines_0030_pkey")
    op.create_table(
        "journal_lines",
        *_lines(_version(), sa.Column("day", sa.Date(), nullable=False)),
        sa.Column("memo", sa.String()),
        sa.Column("source_id", sa.Uuid()),
    )
    op.create_index("ix_journal_lines_version_id", "journal_lines", ["version_id"])
    op.create_index("ix_journal_lines_account_id", "journal_lines", ["account_id"])

    # What is booked stays booked, as the first version of a transaction with the id that the entry had.
    op.execute(
        "INSERT INTO audits (id, user_id, at, cause) "
        "SELECT gen_random_uuid(), user_id, now(), 'upgrade' FROM journal_entries GROUP BY user_id"
    )
    op.execute("INSERT INTO transactions (id, user_id, created_at) SELECT id, user_id, now() FROM journal_entries")
    op.execute(
        "INSERT INTO transaction_versions (id, user_id, transaction_id, number, audit_id, derived_id, day, memo, "
        "source_id, base_currency, gap_from, gap_to, typed, gone) "
        "SELECT gen_random_uuid(), e.user_id, e.id, 1, a.id, e.id, e.day, e.memo, e.source_id, e.base_currency, "
        "e.gap_from, e.gap_to, e.typed, false FROM journal_entries e JOIN audits a ON a.user_id = e.user_id"
    )
    op.execute(
        "INSERT INTO journal_lines (id, version_id, day, position, account_id, direction, amount, currency, rate, "
        "category, cash_flow_type) "
        "SELECT l.id, v.id, v.day, l.position, l.account_id, l.direction, l.amount, l.currency, l.rate, l.category, "
        "l.cash_flow_type FROM journal_lines_0030 l JOIN transaction_versions v ON v.transaction_id = l.entry_id"
    )
    op.drop_table("journal_lines_0030")
    op.drop_table("journal_entries")


def downgrade() -> None:
    """The books are worked out from the rows: the old tables come back empty and the next booking fills them."""
    op.drop_table("journal_lines")
    op.drop_table("transaction_evidence")
    op.drop_table("transaction_versions")
    op.drop_table("transactions")
    op.drop_table("audits")
    op.execute("DELETE FROM accounts WHERE NOT listed")
    op.drop_column("accounts", "listed")
    op.drop_column("resolutions", "transaction_id")
    op.create_table(
        "journal_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _owned(),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("memo", sa.String(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("base_currency", sa.String(3), nullable=False),
        sa.Column("gap_from", sa.Date()),
        sa.Column("gap_to", sa.Date()),
        sa.Column("typed", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_journal_entries_user_id", "journal_entries", ["user_id"])
    entry = sa.Column("entry_id", sa.Uuid(), sa.ForeignKey("journal_entries.id", ondelete="CASCADE"), nullable=False)
    op.create_table("journal_lines", *_lines(entry))
    op.create_index("ix_journal_lines_entry_id", "journal_lines", ["entry_id"])
    op.create_index("ix_journal_lines_account_id", "journal_lines", ["account_id"])
