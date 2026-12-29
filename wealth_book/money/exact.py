"""The one way a number comes in."""

from decimal import Decimal

from wealth_book.money.errors import FloatNotAllowedError


def exact(value: object) -> Decimal:
    """Take a Decimal or an int. A float has already lost precision; a bool is not a number here."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    raise FloatNotAllowedError(f"use Decimal or int, not {type(value).__name__}")
