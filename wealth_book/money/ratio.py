"""A part of a whole."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from wealth_book.money.errors import UndefinedRatioError
from wealth_book.money.exact import exact


@dataclass(frozen=True)
class Ratio:
    """A number without a unit: 0.125 is 12.5 percent."""

    value: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "value", exact(self.value))

    @classmethod
    def fraction(cls, part: Decimal | int, whole: Decimal | int) -> "Ratio":
        part, whole = exact(part), exact(whole)
        if whole == 0:
            raise UndefinedRatioError("a zero whole has no parts")
        return cls(part / whole)

    @classmethod
    def fraction_or_zero(cls, part: Decimal | int, whole: Decimal | int) -> "Ratio":
        part, whole = exact(part), exact(whole)
        return cls(part / whole) if whole else cls(Decimal("0"))

    def to_percent(self) -> Decimal:
        """The percentage at 2 places, half up."""
        return (self.value * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
