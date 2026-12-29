"""the sector and the country or region of a holding, where its list says them

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"


def upgrade() -> None:
    op.add_column("source_holdings", sa.Column("sector", sa.String(), nullable=True))
    op.add_column("source_holdings", sa.Column("geography", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("source_holdings", "geography")
    op.drop_column("source_holdings", "sector")
