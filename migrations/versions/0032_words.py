"""What is said is added and never changed; a row says who said what it is.

Revision ID: 0032
Revises: 0031
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def _owned() -> sa.Column:
    return sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "words",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _owned(),
        sa.Column("number", sa.BigInteger(), sa.Identity(), nullable=False, unique=True),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("aspect", sa.String(), nullable=False),
        sa.Column("value", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column("by_person", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("act", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=True),
        sa.Column("undoes", sa.BigInteger(), nullable=True),
    )
    op.create_index("ix_words_user_id", "words", ["user_id"])
    op.create_index("ix_words_act", "words", ["act"])
    # What was said so far is the first word of its subject.
    op.execute(
        "INSERT INTO words (id, user_id, subject, aspect, value, by_person, reason, at, act) "
        "SELECT id, user_id, subject, 'category', jsonb_build_object('category', category, 'account', account), "
        "by_person, reason, now(), id FROM judgements"
    )
    op.drop_table("judgements")
    op.add_column("resolutions", sa.Column("said_by", sa.String(), nullable=False, server_default=""))
    op.alter_column("resolutions", "said_by", server_default=None)


def downgrade() -> None:
    op.drop_column("resolutions", "said_by")
    op.create_table(
        "judgements",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _owned(),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("account", sa.String(), nullable=True),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("by_person", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("user_id", "subject"),
    )
    op.create_index("ix_judgements_user_id", "judgements", ["user_id"])
    op.execute(
        "INSERT INTO judgements (id, user_id, subject, category, account, reason, by_person) "
        "SELECT DISTINCT ON (user_id, subject) id, user_id, subject, value ->> 'category', value ->> 'account', reason, "
        "by_person FROM words WHERE aspect = 'category' ORDER BY user_id, subject, number DESC"
    )
    op.drop_table("words")
