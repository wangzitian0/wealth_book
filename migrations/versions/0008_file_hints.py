"""what a person says a file is of: the account, the currency, and words that help to read it

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    op.add_column("files", sa.Column("said_currency", sa.String()))
    op.add_column("files", sa.Column("said_beside", sa.Uuid()))
    op.add_column("files", sa.Column("said_note", sa.String()))
    op.create_foreign_key("files_said_beside_fkey", "files", "files", ["said_beside"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_column("files", "said_note")
    op.drop_column("files", "said_beside")
    op.drop_column("files", "said_currency")
