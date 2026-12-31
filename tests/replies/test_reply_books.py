"""A right reply, and a row that the code cannot read: the books of the first, and what is listed of the second."""

import pytest
from through_the_books import BANK, RENT, SALARY, Model, account, book, holds, line, statement

from wealth_book.book.to_confirm import unread


def test_a_right_reply_makes_the_books_that_the_pages_print(model: Model) -> None:
    read = model.read(statement(account([SALARY, RENT], "10000.00", "14000.00")))

    booked = book(read)

    holds(booked, model, accounts=1, rows=2, closing={"4417": "14000"})
    assert booked.on_own("4417") == 14000
    assert booked.differences == []
    assert model.asked == ["first"]


@pytest.mark.parametrize(("opening", "closing"), [(None, "14000.00"), ("10000.00", None)], ids=["closing", "opening"])
def test_one_printed_balance_alone_is_booked(model: Model, opening: str | None, closing: str | None) -> None:
    booked = book(model.read(statement(account([SALARY, RENT], opening, closing))))

    holds(booked, model, accounts=1, rows=2, closing={"4417": "14000"} if closing else {})
    assert booked.on_own("4417") == 14000
    assert booked.differences == []


@pytest.mark.parametrize("balance_after", [None, "4000.00"], ids=["no balance beside it", "a balance beside it"])
def test_a_row_that_cannot_be_read_is_listed_as_open(model: Model, balance_after: str | None) -> None:
    unreadable = line("2026-03-09", "BLUE DOOR RENTALS", "one thousand", "OUT", balance_after)
    read = model.read(statement(account([SALARY, unreadable])))

    booked = book(read)

    holds(booked, model, accounts=1, rows=2, closing={})
    assert booked.on_own("4417") == 5000  # the other row is booked
    file_id = booked.rows[0].file_id
    [point] = unread(booked.rows, [(file_id, f"{BANK}.pdf")])
    assert (point.kind, point.file_id, point.unread) == ("file", file_id, 1)
