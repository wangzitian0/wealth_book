"""looks at pictures, and judging again: what a picture says of a row, what each look cost, and the last judging

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"


def upgrade() -> None:
    op.create_table(
        "row_pictures",
        sa.Column("row_id", sa.Uuid(), sa.ForeignKey("source_rows.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("party", sa.String(), nullable=False),
        sa.Column("memo", sa.String(), nullable=False),
    )
    op.create_table(
        "looks",
        sa.Column("reading_id", sa.Uuid(), sa.ForeignKey("readings.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("done", sa.Boolean(), nullable=False),
        sa.Column("tokens", sa.Integer(), nullable=False),
    )
    op.create_index("ix_looks_user_id", "looks", ["user_id"])

    op.create_table(
        "judge_runs",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("judged", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("judge_runs")
    op.drop_table("looks")
    op.drop_table("row_pictures")
