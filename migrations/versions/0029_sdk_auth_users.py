"""adopt infra2_sdk.auth users columns and api_keys table

Revision ID: 0029
Revises: 0028
"""

import sqlalchemy as sa
from alembic import op
from pydantic import EmailStr, TypeAdapter, ValidationError

revision = "0029"
down_revision = "0028"

_EMAIL_ADAPTER = TypeAdapter(EmailStr)


def _validate_existing_emails(connection: sa.Connection) -> None:
    rows = connection.execute(sa.text("SELECT id, email FROM users ORDER BY email, id")).all()
    invalid: list[str] = []
    by_lower: dict[str, list[str]] = {}
    for user_id, email in rows:
        try:
            _EMAIL_ADAPTER.validate_python(email)
        except ValidationError:
            invalid.append(f"{user_id}: {email!r}")
        by_lower.setdefault(email.lower(), []).append(f"{user_id}: {email!r}")
    duplicates = [f"{lower} -> {', '.join(entries)}" for lower, entries in sorted(by_lower.items()) if len(entries) > 1]
    if invalid or duplicates:
        problems = []
        if invalid:
            problems.append("invalid emails for AuthUser: " + "; ".join(invalid))
        if duplicates:
            problems.append("case-insensitive duplicate emails: " + "; ".join(duplicates))
        raise RuntimeError("Cannot migrate users to infra2_sdk.auth; fix first: " + " | ".join(problems))


def upgrade() -> None:
    _validate_existing_emails(op.get_bind())

    op.alter_column(
        "users",
        "password_hash",
        new_column_name="hashed_password",
        existing_type=sa.String(),
        type_=sa.Text(),
        existing_nullable=False,
    )
    op.alter_column("users", "email", existing_type=sa.String(), type_=sa.Text(), existing_nullable=False)

    op.add_column("users", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.add_column("users", sa.Column("is_superuser", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("users", sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("users", sa.Column("display_name", sa.Text(), nullable=True))

    op.execute(
        """
        UPDATE users
        SET display_name = LEFT(
            COALESCE(
                NULLIF(BTRIM(REGEXP_REPLACE(COALESCE(name, ''), '[[:cntrl:]]', '', 'g')), ''),
                NULLIF(BTRIM(REGEXP_REPLACE(split_part(email, '@', 1), '[[:cntrl:]]', '', 'g')), ''),
                'Account'
            ),
            40
        )
        WHERE display_name IS NULL
        """
    )
    op.alter_column("users", "display_name", nullable=False)

    op.alter_column("users", "id", server_default=sa.text("gen_random_uuid()"))
    op.alter_column("users", "created_at", server_default=sa.func.now())
    op.alter_column("users", "updated_at", server_default=sa.func.now())
    op.alter_column("users", "base_currency", server_default=sa.text("'SGD'"))
    op.alter_column("users", "settings", server_default=sa.text("'{}'::jsonb"))

    op.drop_constraint("users_email_key", "users", type_="unique")
    op.create_index("ix_users_email_lower", "users", [sa.text("lower(email)")], unique=True)

    op.create_table(
        "api_keys",
        sa.Column("id", sa.Uuid(), primary_key=True, default=None),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("prefix", sa.Text(), nullable=False),
        sa.Column("key_hash", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_api_keys_user_id", "api_keys", ["user_id"])
    op.create_index("ix_api_keys_key_hash", "api_keys", ["key_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_api_keys_key_hash", table_name="api_keys")
    op.drop_index("ix_api_keys_user_id", table_name="api_keys")
    op.drop_table("api_keys")

    op.drop_index("ix_users_email_lower", table_name="users")
    op.create_unique_constraint("users_email_key", "users", ["email"])

    op.alter_column("users", "settings", server_default=None)
    op.alter_column("users", "base_currency", server_default=None)
    op.alter_column("users", "updated_at", server_default=None)
    op.alter_column("users", "created_at", server_default=None)
    op.alter_column("users", "id", server_default=None)

    op.drop_column("users", "display_name")
    op.drop_column("users", "is_verified")
    op.drop_column("users", "is_superuser")
    op.drop_column("users", "is_active")

    op.alter_column("users", "email", existing_type=sa.Text(), type_=sa.String(), existing_nullable=False)
    op.alter_column(
        "users",
        "hashed_password",
        new_column_name="password_hash",
        existing_type=sa.Text(),
        type_=sa.String(),
        existing_nullable=False,
    )
