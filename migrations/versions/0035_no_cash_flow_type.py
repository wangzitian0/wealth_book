"""The cash flow statement is laid out by label: nothing says any more what kind of cash a typed line was, and the
reporting standard, which only placed interest among the old activities, chooses nothing.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-30
"""

import sqlalchemy as sa
from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("journal_lines", "cash_flow_type")
    op.drop_column("typed_lines", "cash_flow_type")
    op.drop_column("users", "reporting_standard")


def downgrade() -> None:
    op.add_column("users", sa.Column("reporting_standard", sa.String(), nullable=True))
    op.add_column("typed_lines", sa.Column("cash_flow_type", sa.String(), nullable=True))
    op.add_column("journal_lines", sa.Column("cash_flow_type", sa.String(), nullable=True))
