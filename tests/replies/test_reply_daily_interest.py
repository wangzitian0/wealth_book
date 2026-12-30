"""A table that works an amount out, returned as rows beside the row that books it."""

import pytest
from through_the_books import Model, account, book, holds, line, statement

MONTHLY = line("2026-03-31", "INTEREST FOR MARCH", "10.00", "IN")
DAILY = [line(f"2026-03-{day:02d}", "Daily interest", "1.00", "IN") for day in range(1, 11)]


def test_the_table_shows_as_a_difference_where_the_balances_are_printed(model: Model) -> None:
    read = model.read(statement(account([*DAILY, MONTHLY], "100.00", "110.00")))

    booked = book(read)

    holds(booked, model, accounts=1, rows=11, closing={"4417": "110"})
    [difference] = booked.differences
    assert (difference.amount, difference.money_in) == (10, False)


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="code cannot tell: with no printed balance, the daily figures read as payments of their own",
)
def test_the_table_without_a_printed_balance(model: Model) -> None:
    read = model.read(statement(account([*DAILY, MONTHLY])))

    booked = book(read)

    assert booked.on_own("4417") == 10  # the books say 20
