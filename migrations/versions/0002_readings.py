"""readings, source rows, printed balances, and why a file is not read

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"


def _reading_id() -> sa.Column:
    return sa.Column(
        "reading_id", sa.Uuid(), sa.ForeignKey("readings.id", ondelete="CASCADE"), nullable=False, index=True
    )


def upgrade() -> None:
    op.add_column("files", sa.Column("reason", sa.String()))
    op.create_table(
        "readings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("file_id", sa.Uuid(), sa.ForeignKey("files.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("prompt_version", sa.String(), nullable=False),
        sa.Column("account", sa.String()),
    )
    op.create_table(
        "source_rows",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _reading_id(),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date()),
        sa.Column("direction", sa.String()),
        sa.Column("amount", sa.Numeric(19, 4)),
        sa.Column("currency", sa.String(3)),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("balance_after", sa.Numeric(19, 4)),
        sa.Column("cells", postgresql.JSONB(), nullable=False),
    )
    op.create_table(
        "printed_balances",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _reading_id(),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(19, 4), nullable=False),
        sa.Column("currency", sa.String(3)),
        sa.Column("on", sa.Date()),
    )


def downgrade() -> None:
    op.drop_table("printed_balances")
    op.drop_table("source_rows")
    op.drop_table("readings")
    op.drop_column("files", "reason")
