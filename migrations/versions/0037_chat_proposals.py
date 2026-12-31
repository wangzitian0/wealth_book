"""An answer of the chat can propose changes of transactions, which a person confirms on the page.

Revision ID: 0037
Revises: 0036
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    column = sa.Column("proposals", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb"))
    op.add_column("chat_messages", column)
    op.alter_column("chat_messages", "proposals", server_default=None)


def downgrade() -> None:
    op.drop_column("chat_messages", "proposals")
