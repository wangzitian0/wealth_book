"""Labels: a transaction, or a posting of it, can have several of one group, so a word holds a list of them. A judging of
the labels by the model is kept with how many transactions it moved, so it can be undone.

Revision ID: 0039
Revises: 0038
"""

import sqlalchemy as sa
from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def _runs(key: str, *more: sa.Column) -> None:
    op.create_table(
        "tag_runs",
        sa.Column(key, sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("done", sa.Boolean(), nullable=False),
        *more,
    )
    op.create_index("ix_tag_runs_user_id", "tag_runs", ["user_id"])


def upgrade() -> None:
    # A word said the id of one label, or "" for none.
    op.execute(
        "UPDATE words SET value = CASE WHEN value = '\"\"'::jsonb THEN '[]'::jsonb ELSE jsonb_build_array(value) END "
        "WHERE aspect = 'tag' AND jsonb_typeof(value) = 'string'"
    )
    # A run was kept only while the model was being asked: nothing in it is to be carried over.
    op.drop_table("tag_runs")
    _runs(
        "id",
        sa.Column("tag_id", sa.Uuid(), nullable=True),
        sa.Column("moved", sa.Integer(), nullable=False),
        sa.Column("undone", sa.Boolean(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("tag_runs")
    _runs("tag_id")
    op.execute(
        "UPDATE words SET value = COALESCE(value -> 0, '\"\"'::jsonb) WHERE aspect = 'tag' AND value IS NOT NULL"
    )
