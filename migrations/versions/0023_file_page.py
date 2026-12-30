"""the page of a file: its bank, words and pages that help to read it, and each attempt to read it

Revision ID: 0023
Revises: 0021
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0023"
down_revision = "0021"


def upgrade() -> None:
    op.add_column("files", sa.Column("said_institution", sa.String()))
    op.add_column("files", sa.Column("said_keywords", JSONB()))
    op.add_column("files", sa.Column("said_pages", JSONB()))
    op.create_table(
        "reading_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("file_id", sa.Uuid(), sa.ForeignKey("files.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("reading_id", sa.Uuid(), sa.ForeignKey("readings.id", ondelete="CASCADE")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String()),
        sa.Column("note", sa.String()),
        sa.Column("keywords", JSONB()),
        sa.Column("pages", JSONB()),
    )


def downgrade() -> None:
    op.drop_table("reading_runs")
    op.drop_column("files", "said_pages")
    op.drop_column("files", "said_keywords")
    op.drop_column("files", "said_institution")
