"""What a read gives, from a CSV export or from the pages of a statement, and the check that it adds up."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Row:
    position: int  # the line of a CSV file, or the place of the row among those of a statement; from 1
    date: date | None
    direction: str | None  # "in" or "out"
    amount: Decimal | None  # without a sign
    currency: str | None
    text: str
    balance_after: Decimal | None
    cells: list[str]  # the line of a CSV file; a page has none


@dataclass(frozen=True)
class Balance:
    kind: str
    amount: Decimal  # below zero: the holder owes it
    currency: str | None
    on: date | None


@dataclass(frozen=True)
class Table:
    account: str | None
    rows: list[Row]
    balances: list[Balance]


def moved(rows: Iterable) -> Decimal:
    """What the rows add to the balance. A row that lacks its amount or its direction adds nothing."""
    return sum(
        (row.amount if row.direction == "in" else -row.amount for row in rows if row.amount and row.direction),
        Decimal(0),
    )
