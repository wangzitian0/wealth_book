"""Kinds of things of a person's own, and the units that a movement of a thing bought or sold.

Revision ID: 0043
Revises: 0042
"""

import sqlalchemy as sa
from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def _owned() -> list[sa.Column]:
    user = sa.ForeignKey("users.id", ondelete="CASCADE")
    return [sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("user_id", sa.Uuid(), user, nullable=False)]


def upgrade() -> None:
    op.create_table(
        "asset_kinds",
        *_owned(),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("unit", sa.String(), nullable=False),
        sa.Column("price_source", sa.String(12), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "name"),
    )
    op.create_index("ix_asset_kinds_user_id", "asset_kinds", ["user_id"])
    op.create_table(
        "thing_units",
        *_owned(),
        sa.Column("entry_id", sa.Uuid(), nullable=False),
        sa.Column("units", sa.Numeric(23, 6), nullable=False),
        sa.UniqueConstraint("user_id", "entry_id"),
    )
    op.create_index("ix_thing_units_user_id", "thing_units", ["user_id"])


def downgrade() -> None:
    op.drop_table("thing_units")
    op.drop_table("asset_kinds")
