"""Amounts and dates written as statements print them, although the model is asked to write them another way: with a
comma before the decimals, with a currency sign, with "CR" or "DR", or with the name of the month first."""

import pytest
from through_the_books import Model, account, book, holds, line, statement


@pytest.mark.parametrize(
    ("day", "came", "went", "directions"),
    [
        ("2026-03-05", "5.000,00", "1.000,00", ("IN", "OUT")),
        ("2026-03-05", "5000,00", "1000,00", ("IN", "OUT")),
        ("2026-03-05", "€5,000.00", "€ 1,000.00", ("IN", "OUT")),
        ("2026-03-05", "5000.00 CR", "1000.00 DR", ("IN", "OUT")),
        ("2026-03-05", "5,000.00CR", "1,000.00Dr.", (None, None)),  # the mark alone says which way
        ("Mar 5, 2026", "5000.00", "1000.00", ("IN", "OUT")),
        ("March 5 2026", "5000.00", "1000.00", ("IN", "OUT")),
    ],
)
def test_rows_without_printed_balances_are_booked(model: Model, day, came, went, directions) -> None:
    rows = [line(day, "NORTHWIND PAYROLL", came, directions[0]), line(day, "BLUE DOOR RENTALS", went, directions[1])]
    read = model.read(statement(account(rows)))

    booked = book(read)

    holds(booked, model, accounts=1, rows=2, closing={})
    assert booked.on_own("4417") == 4000


@pytest.mark.parametrize(
    ("card", "opening", "direction", "amount", "closing", "held"),
    [
        (False, "10,000.00 CR", "IN", "4000.00", "14,000.00 CR", "14000"),
        (False, "500.00 DR", "IN", "5000.00", "4500.00 CR", "4500"),  # overdrawn at the start
        (True, "500.00 DR", "OUT", "100.00", "600.00 DR", "-600"),  # owed on a card
        (True, "50.00 CR", "OUT", "100.00", "50.00 DR", "-50"),  # first in the holder's favour, then owed
        (False, "10.000,00", "IN", "4.000,00", "14.000,00", "14000"),
    ],
)
def test_a_printed_balance_with_a_mark_is_in_the_books(
    model: Model, card, opening, direction, amount, closing, held
) -> None:
    rows = [line("2026-03-09", "HILLTOP CLINIC", amount, direction)]
    read = model.read(statement(account(rows, opening, closing, card=card)))

    booked = book(read)

    holds(booked, model, accounts=1, rows=1, closing={"4417": held})
    assert booked.on_own("4417") == int(held)
    assert booked.differences == []
