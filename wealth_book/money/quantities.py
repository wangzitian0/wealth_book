"""Holdings: their kind, their units, and the price of a unit."""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from functools import total_ordering

from wealth_book.money.amounts import Money
from wealth_book.money.currency import Currency, as_currency
from wealth_book.money.errors import FloatNotAllowedError, InvalidUnitError, UndefinedRatioError, UnitMismatchError
from wealth_book.money.exact import exact

_SIX_PLACES = Decimal("0.000001")
_UNIT = re.compile(r"[a-z][a-z0-9_-]*")


class AssetType(StrEnum):
    """The kind of a holding."""

    STOCK = "stock"
    BOND = "bond"
    ETF = "etf"
    MUTUAL_FUND = "mutual_fund"
    PROPERTY = "property"
    CASH = "cash"
    OTHER = "other"


@dataclass(frozen=True)
class Unit:
    """What a quantity counts, such as `shares`."""

    code: str

    def __post_init__(self) -> None:
        code = self.code.strip().lower() if isinstance(self.code, str) else ""
        if not _UNIT.fullmatch(code):
            raise InvalidUnitError(f"not a unit: {self.code!r}")
        object.__setattr__(self, "code", code)


def _as_unit(value: Unit | str) -> Unit:
    return value if isinstance(value, Unit) else Unit(value)


def _six_places(value: object) -> Decimal:
    number = exact(value)
    if not number.is_finite():
        raise FloatNotAllowedError("a quantity or a unit price is finite")
    return number.quantize(_SIX_PLACES, rounding=ROUND_HALF_UP)


@total_ordering
@dataclass(frozen=True)
class Quantity:
    """How many units, at 6 places, half up."""

    value: Decimal
    unit: Unit

    def __post_init__(self) -> None:
        object.__setattr__(self, "value", _six_places(self.value))
        object.__setattr__(self, "unit", _as_unit(self.unit))

    def _value_of(self, other: "Quantity") -> Decimal:
        if not isinstance(other, Quantity):
            raise TypeError(f"expected Quantity, not {type(other).__name__}")
        if other.unit != self.unit:
            raise UnitMismatchError(f"{self.unit.code} and {other.unit.code} are different units")
        return other.value

    def __add__(self, other: "Quantity") -> "Quantity":
        return Quantity(self.value + self._value_of(other), self.unit)

    def __sub__(self, other: "Quantity") -> "Quantity":
        return Quantity(self.value - self._value_of(other), self.unit)

    def __lt__(self, other: "Quantity") -> bool:
        return self.value < self._value_of(other)


@dataclass(frozen=True)
class UnitPrice:
    """Money for one unit, at 6 places, half up. Times a quantity it is Money."""

    rate: Decimal
    currency: Currency
    unit: Unit

    def __post_init__(self) -> None:
        object.__setattr__(self, "rate", _six_places(self.rate))
        object.__setattr__(self, "currency", as_currency(self.currency))
        object.__setattr__(self, "unit", _as_unit(self.unit))

    @classmethod
    def from_total(cls, money: Money, quantity: Quantity) -> "UnitPrice":
        if quantity.value == 0:
            raise UndefinedRatioError("a zero quantity has no unit price")
        return cls(money.amount / quantity.value, money.currency, quantity.unit)

    def __mul__(self, quantity: Quantity) -> Money:
        if not isinstance(quantity, Quantity):
            return NotImplemented
        if quantity.unit != self.unit:
            raise UnitMismatchError(f"a price per {self.unit.code} cannot price {quantity.unit.code}")
        return Money(self.rate * quantity.value, self.currency)
