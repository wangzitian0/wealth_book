"""The vectors: inputs and expected values written by hand, as strings."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from wealth_book.money import (
    ISO_4217_CODES,
    Currency,
    ExchangeRate,
    InvalidCurrencyError,
    InvalidUnitError,
    Money,
    Quantity,
    Ratio,
    UndefinedRatioError,
    Unit,
    UnitMismatchError,
    UnitPrice,
    convert,
    for_display,
    normalize_currency_code,
)

VECTORS = json.loads((Path(__file__).parent / "vectors.json").read_text())


def cases(group: str):
    return pytest.mark.parametrize("case", VECTORS[group], ids=str)


def test_the_currency_codes() -> None:
    assert ISO_4217_CODES == frozenset(VECTORS["iso4217"])


@cases("currency_normalize")
def test_a_code_is_stripped_and_upper_cased(case) -> None:
    text, code = case
    assert normalize_currency_code(text) == code
    assert Currency(text).code == code


@cases("currency_invalid")
def test_a_code_outside_iso_4217_is_refused(case) -> None:
    with pytest.raises(InvalidCurrencyError):
        Currency(case)


@cases("predicates")
def test_an_amount_compares_with_zero(case) -> None:
    amount, code, is_zero, is_positive, is_negative = case
    money, zero = Money(Decimal(amount), code), Money.zero(code)
    assert (money == zero, money > zero, money < zero) == (is_zero, is_positive, is_negative)


@cases("sum")
def test_a_sum(case) -> None:
    items, code, expected = case
    total = Money.sum((Money(Decimal(amount), currency) for amount, currency in items), currency=code)
    assert total == Money(Decimal(expected), code)


@cases("rounding")
def test_an_amount_is_stored_and_shown(case) -> None:
    amount, stored, shown = case
    money = Money(Decimal(amount), "USD")
    assert str(money.quantize().amount) == stored
    assert str(for_display(money)) == shown


@cases("convert")
def test_a_conversion(case) -> None:
    amount, base, rate, quote, expected = case
    result = convert(Money(Decimal(amount), base), ExchangeRate(base, quote, Decimal(rate)))
    assert (str(result.amount), result.currency.code) == (expected, quote)


@cases("to_percent")
def test_a_percentage(case) -> None:
    ratio, percent = case
    assert str(Ratio(Decimal(ratio)).to_percent()) == percent


@cases("percent_of")
def test_a_part_of_a_whole_in_percent(case) -> None:
    part, whole, percent = case
    assert str(Ratio.fraction(Decimal(part), Decimal(whole)).to_percent()) == percent


@cases("fraction_or_zero")
def test_a_zero_whole(case) -> None:
    part, whole, expected = (Decimal(text) for text in case)
    assert Ratio.fraction_or_zero(part, whole).value == expected
    if not whole:
        with pytest.raises(UndefinedRatioError):
            Ratio.fraction(part, whole)


@cases("unit_normalize")
def test_a_unit_is_stripped_and_lower_cased(case) -> None:
    text, code = case
    assert Unit(text).code == code


@cases("unit_invalid")
def test_a_unit_that_is_not_a_word_is_refused(case) -> None:
    with pytest.raises(InvalidUnitError):
        Unit(case)


@cases("quantity")
def test_a_quantity_has_6_places(case) -> None:
    value, unit, expected = case
    assert str(Quantity(Decimal(value), unit).value) == expected


@cases("quantity_ratio")
def test_the_ratio_of_two_quantities(case) -> None:
    part, whole, unit, expected, percent = case
    ratio = Ratio.fraction(Quantity(Decimal(part), unit).value, Quantity(Decimal(whole), unit).value)
    assert ratio.value == Decimal(expected)
    assert str(ratio.to_percent()) == percent


@cases("unit_price")
def test_a_unit_price_has_6_places(case) -> None:
    rate, currency, unit, expected = case
    assert str(UnitPrice(Decimal(rate), currency, unit).rate) == expected


@cases("product")
def test_a_price_times_a_quantity(case) -> None:
    rate, currency, unit, quantity, expected = case
    money = UnitPrice(Decimal(rate), currency, unit) * Quantity(Decimal(quantity), unit)
    assert money == Money(Decimal(expected), currency)


@cases("from_total")
def test_a_price_from_a_total(case) -> None:
    amount, currency, quantity, unit, expected = case
    price = UnitPrice.from_total(Money(Decimal(amount), currency), Quantity(Decimal(quantity), unit))
    assert (str(price.rate), price.currency.code, price.unit.code) == (expected, currency, unit)


@cases("from_total_undefined")
def test_no_price_from_a_zero_quantity(case) -> None:
    amount, currency, quantity, unit = case
    with pytest.raises(UndefinedRatioError):
        UnitPrice.from_total(Money(Decimal(amount), currency), Quantity(Decimal(quantity), unit))


@cases("unit_mismatch")
def test_a_price_refuses_another_unit(case) -> None:
    rate, currency, unit, quantity, other_unit = case
    with pytest.raises(UnitMismatchError):
        UnitPrice(Decimal(rate), currency, unit) * Quantity(Decimal(quantity), other_unit)
