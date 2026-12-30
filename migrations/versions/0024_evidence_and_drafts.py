"""a typed entry that is kept as a draft, and the typed entry of a recorded dividend

Revision ID: 0024
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0020"


def upgrade() -> None:
    op.add_column("typed_entries", sa.Column("draft", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("withheld_taxes", sa.Column("entry_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    op.drop_column("withheld_taxes", "entry_id")
    op.drop_column("typed_entries", "draft")
