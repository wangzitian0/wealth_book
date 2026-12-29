"""a deleted file stays, and its bytes can be uploaded again

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    op.add_column("files", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    op.drop_constraint("files_user_id_hash_key", "files")
    op.create_index(
        "files_live_hash", "files", ["user_id", "hash"], unique=True, postgresql_where=sa.text("deleted_at IS NULL")
    )


def downgrade() -> None:
    op.execute("DELETE FROM files WHERE deleted_at IS NOT NULL")
    op.drop_index("files_live_hash", "files")
    op.create_unique_constraint("files_user_id_hash_key", "files", ["user_id", "hash"])
    op.drop_column("files", "deleted_at")
