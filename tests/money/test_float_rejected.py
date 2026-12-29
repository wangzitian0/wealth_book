"""A float never becomes a number of money."""

from decimal import Decimal, Overflow, localcontext

import pytest

from wealth_book.money import (
    ExchangeRate,
    FloatNotAllowedError,
    Money,
    MoneyError,
    Quantity,
    Ratio,
    UnitPrice,
    to_money,
)

BUILDERS = {
    "money": lambda number: Money(number, "SGD"),
    "to-money": lambda number: to_money(number),
    "exchange-rate": lambda number: ExchangeRate("USD", "SGD", number),
    "quantity": lambda number: Quantity(number, "shares"),
    "unit-price": lambda number: UnitPrice(number, "SGD", "shares"),
    "ratio": lambda number: Ratio(number),
    "ratio-part": lambda number: Ratio.fraction(number, 1),
    "ratio-whole": lambda number: Ratio.fraction(1, number),
    "ratio-or-zero-part": lambda number: Ratio.fraction_or_zero(number, 0),
    "ratio-or-zero-whole": lambda number: Ratio.fraction_or_zero(1, number),
}


@pytest.mark.parametrize("number", [0.1, True], ids=["float", "bool"])
@pytest.mark.parametrize("build", BUILDERS.values(), ids=BUILDERS.keys())
def test_a_float_or_a_bool_is_refused(build, number) -> None:
    with pytest.raises(FloatNotAllowedError) as refused:
        build(number)
    assert isinstance(refused.value, MoneyError) and isinstance(refused.value, TypeError)


@pytest.mark.parametrize("build", BUILDERS.values(), ids=BUILDERS.keys())
def test_an_int_is_taken(build) -> None:
    build(2)


def test_money_is_not_multiplied_by_a_float() -> None:
    with pytest.raises(TypeError):
        Money(Decimal("1.00"), "SGD") * 0.1


def test_a_price_is_not_multiplied_by_a_float() -> None:
    with pytest.raises(TypeError):
        UnitPrice(Decimal("1.00"), "SGD", "shares") * 0.1


@pytest.mark.parametrize("text", ["NaN", "sNaN", "Infinity", "-Infinity"])
def test_money_a_quantity_and_a_unit_price_are_finite(text):
    with pytest.raises(FloatNotAllowedError):
        Money(Decimal(text), "USD")
    with pytest.raises(FloatNotAllowedError):
        Quantity(Decimal(text), "shares")
    with pytest.raises(FloatNotAllowedError):
        UnitPrice(Decimal(text), "USD", "shares")


def test_arithmetic_makes_no_infinite_money():
    huge = Money(Decimal("9E+999999"), "USD")
    with localcontext() as context:
        context.traps[Overflow] = False  # the sum is Infinity, not an exception of decimal
        with pytest.raises(FloatNotAllowedError):
            huge + huge
