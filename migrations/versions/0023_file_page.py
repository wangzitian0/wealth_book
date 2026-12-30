"""what a person says a file is of: its bank

Revision ID: 0023
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0019"


def upgrade() -> None:
    op.add_column("files", sa.Column("said_institution", sa.String()))


def downgrade() -> None:
    op.drop_column("files", "said_institution")
