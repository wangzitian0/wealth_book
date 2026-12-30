"""Every direction of an account swapped. With both balances printed, the rows then reach them only as amounts that are
owed, as on a card: the same figures a card gives whose reply does not say that it is one."""

import pytest
from through_the_books import RENT, SALARY, Model, account, book, holds, line, statement

SWAPPED = statement(account([SALARY | {"direction": "OUT"}, RENT | {"direction": "IN"}], "10000.00", "14000.00"))


def test_a_bank_account_read_with_every_direction_swapped_is_asked_about_again(model: Model) -> None:
    read = model.read(SWAPPED, again=(statement(account([SALARY, RENT], "10000.00", "14000.00")),))

    booked = book(read)

    holds(booked, model, accounts=1, rows=2, closing={"4417": "14000"})
    assert not read[0].card
    assert model.asked == ["first", "again"]


def test_a_card_that_no_reply_calls_one_is_still_a_debt(model: Model) -> None:
    rows = [
        line("2026-03-05", "HILLTOP CLINIC", "5000.00", "OUT"),
        line("2026-03-09", "PAYMENT RECEIVED", "1000.00", "IN"),
    ]
    read = model.read(statement(account(rows, "10000.00", "14000.00")))

    booked = book(read)

    holds(booked, model, accounts=1, rows=2, closing={"4417": "-14000"})
    assert read[0].card
    assert model.asked == ["first", "again"]  # it was asked whether it is one, once


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="code cannot tell: where the model repeats itself, the figures are those of a card",
)
def test_a_bank_account_read_swapped_twice(model: Model) -> None:
    read = model.read(SWAPPED)

    holds(book(read), model, accounts=1, rows=2, closing={"4417": "14000"})
