"""a person's answer can name an account of their own

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    op.add_column("judgements", sa.Column("account", sa.String()))


def downgrade() -> None:
    op.drop_column("judgements", "account")
