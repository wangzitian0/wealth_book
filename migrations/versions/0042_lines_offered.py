"""The other lines that a record which waits may be.

Revision ID: 0042
Revises: 0041
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Worked out again each time the books are: none is offered until then.
    op.add_column("held_records", sa.Column("may_be", postgresql.JSONB(), nullable=False, server_default="[]"))
    op.alter_column("held_records", "may_be", server_default=None)


def downgrade() -> None:
    op.drop_column("held_records", "may_be")
