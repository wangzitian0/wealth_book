"""What a person said a thing is that they added, and a rate that they set beside the fetched one of its day.

Revision ID: 0041
Revises: 0040
"""

import sqlalchemy as sa
from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None

_ONE_RATE = "exchange_rates_user_id_currency_quote_day_key"
_A_RATE_OF_EACH = "exchange_rates_user_id_currency_quote_day_stated_key"


def upgrade() -> None:
    op.add_column("account_words", sa.Column("asset_kind", sa.String(), nullable=True))
    op.add_column("trades", sa.Column("kind", sa.String(), nullable=True))
    op.drop_constraint(_ONE_RATE, "exchange_rates")
    op.create_unique_constraint(_A_RATE_OF_EACH, "exchange_rates", ["user_id", "currency", "quote", "day", "stated"])


def downgrade() -> None:
    op.execute(
        "DELETE FROM exchange_rates AS of USING exchange_rates AS said WHERE said.stated AND NOT of.stated"
        " AND (said.user_id, said.currency, said.quote, said.day) = (of.user_id, of.currency, of.quote, of.day)"
    )
    op.drop_constraint(_A_RATE_OF_EACH, "exchange_rates")
    op.create_unique_constraint(_ONE_RATE, "exchange_rates", ["user_id", "currency", "quote", "day"])
    op.drop_column("trades", "kind")
    op.drop_column("account_words", "asset_kind")
