"""Money, exchange rates, and the rounding of amounts."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from functools import total_ordering

from wealth_book.money.currency import DISPLAY_PLACES, Currency, as_currency
from wealth_book.money.errors import CurrencyMismatchError, FloatNotAllowedError, InvalidExchangeRateError
from wealth_book.money.exact import exact

_STORED = Decimal("0.0001")


def to_money(value: Decimal) -> Decimal:
    """Round to the 4 places that are stored, half to even."""
    return exact(value).quantize(_STORED, rounding=ROUND_HALF_EVEN)


@total_ordering
@dataclass(frozen=True)
class Money:
    """An amount in one currency. The amount is kept as given until `quantize`."""

    amount: Decimal
    currency: Currency

    def __post_init__(self) -> None:
        amount = exact(self.amount)
        if not amount.is_finite():
            raise FloatNotAllowedError("an amount of money is finite")
        object.__setattr__(self, "amount", amount)
        object.__setattr__(self, "currency", as_currency(self.currency))

    @classmethod
    def zero(cls, currency: Currency | str) -> "Money":
        return cls(Decimal("0"), currency)

    @classmethod
    def sum(cls, items: Iterable["Money"], currency: Currency | str | None = None) -> "Money":
        """Add amounts of one currency. An empty sum needs the currency."""
        items = list(items)
        if currency is None:
            if not items:
                raise ValueError("an empty sum needs a currency")
            currency = items[0].currency
        total = cls.zero(currency)
        for item in items:
            total += item
        return total

    def quantize(self) -> "Money":
        return Money(to_money(self.amount), self.currency)

    def _amount_of(self, other: "Money") -> Decimal:
        if not isinstance(other, Money):
            raise TypeError(f"expected Money, not {type(other).__name__}")
        if other.currency != self.currency:
            raise CurrencyMismatchError(f"{self.currency.code} and {other.currency.code} need convert()")
        return other.amount

    def __add__(self, other: "Money") -> "Money":
        return Money(self.amount + self._amount_of(other), self.currency)

    def __sub__(self, other: "Money") -> "Money":
        return Money(self.amount - self._amount_of(other), self.currency)

    def __lt__(self, other: "Money") -> bool:
        return self.amount < self._amount_of(other)


def for_display(money: Money) -> Decimal:
    """Round to the places of the currency, half to even: what is shown, and what a bank moves."""
    places = DISPLAY_PLACES.get(money.currency.code, 2)
    return money.amount.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)


@dataclass(frozen=True)
class ExchangeRate:
    """One unit of `base` is `rate` units of `quote`."""

    base: Currency
    quote: Currency
    rate: Decimal

    def __post_init__(self) -> None:
        rate = exact(self.rate)
        if not (rate.is_finite() and rate > 0):
            raise InvalidExchangeRateError(f"an exchange rate is finite and above zero, not {rate}")
        object.__setattr__(self, "base", as_currency(self.base))
        object.__setattr__(self, "quote", as_currency(self.quote))
        object.__setattr__(self, "rate", rate)


def convert(money: Money, rate: ExchangeRate) -> Money:
    """Turn money in the base of the rate into its quote currency, at the stored places."""
    if money.currency != rate.base:
        raise CurrencyMismatchError(f"a {rate.base.code} rate cannot convert {money.currency.code}")
    return Money(to_money(money.amount * rate.rate), rate.quote)
