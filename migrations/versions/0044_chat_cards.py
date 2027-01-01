"""The cards under an answer of the chat.

Revision ID: 0044
Revises: 0043
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    column = sa.Column("cards", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb"))
    op.add_column("chat_messages", column)
    op.alter_column("chat_messages", "cards", server_default=None)


def downgrade() -> None:
    op.drop_column("chat_messages", "cards")
