"""What was earned and spent, and what money came and went, in each day, week or month of a period: the bars of the
income statement and of the cash flow. It adds up what those two statements add up, cut by the day of each movement."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from wealth_book import book
from wealth_book.reporting.books import ZERO, Books
from wealth_book.reporting.cash_flow import cash_flow
from wealth_book.reporting.income_statement import earned_in
from wealth_book.reporting.net_worth import By, buckets
from wealth_book.reporting.overview import first_day


def _money(moved: list[Decimal]) -> dict:
    money_in = sum((of for of in moved if of > 0), ZERO)
    money_out = -sum((of for of in moved if of < 0), ZERO)
    return {"money_in": money_in, "money_out": money_out, "net_cash": money_in - money_out}


def _missing(covered: Sequence[book.Coverage], first: date, last: date) -> bool:
    """A statement is expected of these days and none is in: of an account from the month of its first statement on, up
    to the one that it ended in. Where no statement was ever expected, none is missing."""
    months = [
        f"{of // 12}-{of % 12 + 1:02d}" for of in range(first.year * 12 + first.month - 1, last.year * 12 + last.month)
    ]
    expected = [
        month in of.months
        for of in covered
        for month in months
        if month >= of.months[0] and (of.ended is None or month <= f"{of.ended:%Y-%m}")
    ]
    return bool(expected) and not any(expected)


def series(books: Books, covered: Sequence[book.Coverage], start: date, end: date, by: By) -> dict:
    """`income` and `expenses` have what no record says on the side that it falls on, as the income statement shows it.
    `money_in` and `money_out` are the movements of the cash flow, with what no record says and what a statement does not
    add up to. What the rates did to held cash is in `totals.net_cash`, as the statement has it, and in no bucket.
    `no_statement`: a statement is missing and nothing was typed of these days; `typed_value`: a person typed what a
    thing is worth on one of them; `begun`: the books have something by the last of them."""
    spans = buckets(start, end, by)
    flow = cash_flow(books, start, end)
    moved = [(of["paid"].day, of["amount"]) for of in flow["moves"]]
    for name in ("unexplained_behind", "statement_difference_behind"):
        moved += [(entry.day, amount) for entry, amount in flow[name]["entries"]]
    points = []
    for (first, last), earned in zip(spans, earned_in(books, spans), strict=True):
        unsaid = earned["unexplained"]
        points.append(
            {
                "start_date": first,
                "end_date": last,
                "begun": first_day(books, last) is not None,
                "no_statement": _missing(covered, first, last)
                and not any(entry.typed and first <= entry.day <= last for entry in books.entries),
                "typed_value": any(of.day >= first and of.day <= last for of in books.valuations),
                "income": earned["total_income"] + max(unsaid, ZERO),
                "expenses": earned["total_expenses"] - min(unsaid, ZERO),
                "net_income": earned["net_income"],
                **_money([amount for day, amount in moved if first <= day <= last]),
            }
        )
    totals = _money([amount for _, amount in moved]) | {"net_cash": flow["summary"]["net_cash_flow"]}
    return {
        "start_date": start,
        "end_date": end,
        "currency": books.base,
        "points": points,
        "totals": totals,
        "fx_warnings": flow["fx_warnings"],
    }
