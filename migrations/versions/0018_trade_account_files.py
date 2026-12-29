"""the files of the account that a typed trade says, by which it is found when the account gets another id

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"


def upgrade() -> None:
    files = sa.Column("account_files", sa.ARRAY(sa.Uuid()), nullable=False, server_default="{}")
    op.add_column("trades", files)


def downgrade() -> None:
    op.drop_column("trades", "account_files")
