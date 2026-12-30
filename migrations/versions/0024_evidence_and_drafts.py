"""a typed entry that is kept as a draft, the typed entry of a recorded dividend, and the evidence of a typed value

Revision ID: 0024
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0020"


def upgrade() -> None:
    op.add_column("typed_entries", sa.Column("draft", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("withheld_taxes", sa.Column("entry_id", sa.Uuid(), nullable=True))
    op.add_column("valuations", sa.Column("source", sa.String(120), nullable=True))
    op.add_column("valuations", sa.Column("evidence_sha256", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("valuations", "evidence_sha256")
    op.drop_column("valuations", "source")
    op.drop_column("withheld_taxes", "entry_id")
    op.drop_column("typed_entries", "draft")
