"""an account's code and description, whether it is still in use, the kind that the model suggests, and the pages
behind an answer of the chat

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0019"
down_revision = "0018"


def upgrade() -> None:
    for table in ("accounts", "account_words"):
        op.add_column(table, sa.Column("code", sa.String()))
        op.add_column(table, sa.Column("description", sa.String()))
    op.add_column("accounts", sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("account_words", sa.Column("active", sa.Boolean()))
    op.add_column("account_words", sa.Column("suggested_kind", sa.String()))
    op.add_column("chat_messages", sa.Column("links", JSONB(), nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("chat_messages", "links")
    op.drop_column("account_words", "suggested_kind")
    for table in ("account_words", "accounts"):
        for name in ("active", "description", "code"):
            op.drop_column(table, name)
