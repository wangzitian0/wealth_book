"""Rounding, storing and showing amounts, and what money refuses."""

import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from wealth_book.money import (
    AssetType,
    Currency,
    CurrencyMismatchError,
    ExchangeRate,
    InvalidCurrencyError,
    InvalidExchangeRateError,
    Money,
    Quantity,
    UnitMismatchError,
    convert,
    for_display,
    to_money,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("10", "10.0000"),
        ("3.14159", "3.1416"),
        ("0.1", "0.1000"),
        ("-0.00125", "-0.0012"),
        ("-0.00145", "-0.0014"),
        ("99.99", "99.9900"),
        ("-42.00", "-42.0000"),
        ("0.00125", "0.0012"),
        ("0.00135", "0.0014"),
        ("0.00145", "0.0014"),
        ("0.00155", "0.0016"),
        ("2.00005", "2.0000"),
    ],
)
def test_to_money_keeps_4_places_half_to_even(value: str, expected: str) -> None:
    assert str(to_money(Decimal(value))) == expected


@pytest.mark.parametrize(
    ("amount", "stored", "shown"),
    [("12.345", "12.3450", "12.34"), ("12.355", "12.3550", "12.36"), ("12.3456", "12.3456", "12.35")],
)
def test_3_or_4_places_are_stored_as_they_are_and_rounded_only_when_shown(amount, stored, shown) -> None:
    money = Money(Decimal(amount), "USD")

    assert str(for_display(money)) == shown
    assert str(money.amount) == amount
    assert str(to_money(money.amount)) == stored
    assert str(money.quantize().amount) == stored


@pytest.mark.parametrize(
    ("amount", "code", "shown"),
    [
        ("0.5", "JPY", "0"),
        ("1.5", "JPY", "2"),
        ("1.0005", "KWD", "1.000"),
        ("1.0015", "KWD", "1.002"),
        ("1.005", "SGD", "1.00"),
        ("0.1234", "XAU", "0.1234"),
    ],
)
def test_an_amount_is_shown_with_the_places_of_its_currency(amount: str, code: str, shown: str) -> None:
    assert str(for_display(Money(Decimal(amount), code))) == shown


@pytest.mark.parametrize("code", ["XYZ", "US", None, 840])
def test_an_unknown_currency_is_refused(code) -> None:
    with pytest.raises(InvalidCurrencyError):
        Currency(code)
    with pytest.raises(InvalidCurrencyError):
        Money(Decimal("1"), code)


@pytest.mark.parametrize(
    "mix",
    [
        lambda usd, sgd: usd + sgd,
        lambda usd, sgd: usd - sgd,
        lambda usd, sgd: usd < sgd,
        lambda usd, sgd: usd <= sgd,
        lambda usd, sgd: usd > sgd,
        lambda usd, sgd: usd >= sgd,
        lambda usd, sgd: Money.sum([usd, sgd]),
        lambda usd, sgd: Money.sum([usd], currency="SGD"),
    ],
    ids=["add", "subtract", "lt", "le", "gt", "ge", "sum", "sum-as-another"],
)
def test_two_currencies_never_meet(mix) -> None:
    with pytest.raises(CurrencyMismatchError):
        mix(Money(Decimal("1"), "USD"), Money(Decimal("1"), "SGD"))


def test_amounts_of_one_currency_add_subtract_and_compare() -> None:
    small, large = Money(Decimal("1.25"), "SGD"), Money(Decimal("3"), "sgd")

    assert small + large == Money(Decimal("4.25"), Currency("SGD"))
    assert small - large == Money(Decimal("-1.75"), "SGD")
    assert small < large and small <= large and large > small and large >= small
    assert Money.sum(iter([small, large])) == Money(Decimal("4.25"), "SGD")
    assert Money.zero("SGD") == Money(0, "SGD")


def test_an_empty_sum_needs_a_currency() -> None:
    with pytest.raises(ValueError):
        Money.sum([])


def test_a_rate_converts_only_its_base_currency() -> None:
    rate = ExchangeRate("usd", "SGD", Decimal("1.35"))

    assert convert(Money(Decimal("2"), "USD"), rate) == Money(Decimal("2.70"), "SGD")
    with pytest.raises(CurrencyMismatchError):
        convert(Money(Decimal("2"), "SGD"), rate)


@pytest.mark.parametrize("rate", ["0", "-1.35", "NaN", "Infinity"])
def test_a_rate_is_finite_and_above_zero(rate: str) -> None:
    with pytest.raises(InvalidExchangeRateError):
        ExchangeRate("USD", "SGD", Decimal(rate))


def test_quantities_of_one_unit_add_subtract_and_compare() -> None:
    two, five = Quantity(2, "shares"), Quantity(5, "Shares")

    assert two + five == Quantity(7, "shares")
    assert two - five == Quantity(-3, "shares")
    assert two < five and five > two and two <= two
    with pytest.raises(UnitMismatchError):
        two + Quantity(1, "contracts")
    with pytest.raises(UnitMismatchError):
        two < Quantity(1, "contracts")


def test_the_kinds_of_a_holding() -> None:
    assert [kind.value for kind in AssetType] == ["stock", "bond", "etf", "mutual_fund", "property", "cash", "other"]


def test_money_needs_only_the_standard_library() -> None:
    # -I -S: no installed package can be imported.
    code = (
        f"import sys; sys.path.insert(0, {str(ROOT)!r}); import wealth_book.money; "
        "print(*(name for name in sys.modules if name.startswith('wealth_book.')))"
    )
    run = subprocess.run([sys.executable, "-I", "-S", "-c", code], capture_output=True, text=True, check=True)

    loaded = run.stdout.split()
    assert loaded and all(name.split(".")[1] == "money" for name in loaded)
