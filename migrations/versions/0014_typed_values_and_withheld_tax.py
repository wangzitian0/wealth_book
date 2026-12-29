"""what a person types: values of things, and the tax that was withheld from a dividend

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    op.create_table(
        "valuations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("value", sa.Numeric(19, 4), nullable=False),
        sa.Column("basis", sa.String()),
        sa.Column("note", sa.String()),
        sa.UniqueConstraint("user_id", "kind", "name", "day"),
    )

    op.create_table(
        "withheld_taxes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("net", sa.Numeric(19, 4), nullable=False),
        sa.Column("tax", sa.Numeric(19, 4), nullable=False),
        sa.Column("security", sa.String(), nullable=False),
        sa.UniqueConstraint("user_id", "day", "currency", "net", "security"),
    )


def downgrade() -> None:
    op.drop_table("withheld_taxes")
    op.drop_table("valuations")
