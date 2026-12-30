"""the total that a list of holdings prints, and which of its lines are bonds, priced per 100

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"


def upgrade() -> None:
    op.add_column("reading_accounts", sa.Column("holdings_total", sa.Numeric(19, 4), nullable=True))
    op.add_column("source_holdings", sa.Column("bond", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("source_holdings", "bond")
    op.drop_column("reading_accounts", "holdings_total")
