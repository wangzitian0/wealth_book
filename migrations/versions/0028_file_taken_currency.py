"""the currency of the amounts of a file for which neither the file nor a person names one

Revision ID: 0028
Revises: 0025
"""

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0025"


def upgrade() -> None:
    op.add_column("files", sa.Column("taken_currency", sa.String(3), nullable=True))
    op.execute("UPDATE files SET taken_currency = users.base_currency FROM users WHERE users.id = files.user_id")
    op.alter_column("files", "taken_currency", nullable=False)


def downgrade() -> None:
    op.drop_column("files", "taken_currency")
