"""what a person says a file is of: its bank, and words and pages that help to read it

Revision ID: 0023
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0023"
down_revision = "0019"


def upgrade() -> None:
    op.add_column("files", sa.Column("said_institution", sa.String()))
    op.add_column("files", sa.Column("said_keywords", JSONB()))
    op.add_column("files", sa.Column("said_pages", JSONB()))


def downgrade() -> None:
    op.drop_column("files", "said_pages")
    op.drop_column("files", "said_keywords")
    op.drop_column("files", "said_institution")
