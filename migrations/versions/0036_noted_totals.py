"""A typed entry can know its month alone, and a person can note what an account changed by over months.

Revision ID: 0036
Revises: 0035
"""

import sqlalchemy as sa
from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("typed_entries", sa.Column("month_only", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column("typed_entries", "month_only", server_default=None)
    op.create_table(
        "noted_totals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("first_day", sa.Date(), nullable=False),
        sa.Column("last_day", sa.Date(), nullable=False),
        sa.Column("change", sa.Numeric(19, 4), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("void_reason", sa.String(), nullable=True),
    )
    op.create_index("ix_noted_totals_user_id", "noted_totals", ["user_id"])


def downgrade() -> None:
    op.drop_table("noted_totals")
    op.drop_column("typed_entries", "month_only")
