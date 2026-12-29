"""an exchange rate says whether a person stated it

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    # Every rate there is was stated.
    op.add_column("exchange_rates", sa.Column("stated", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    op.drop_column("exchange_rates", "stated")
