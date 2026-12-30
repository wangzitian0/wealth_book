"""The three answers about what the payers are."""

import json

import pytest
from through_the_books import Model, account, book, holds, line, statement

from wealth_book.book import CATEGORIES, Category

RENT_PAID = line("2026-03-05", "BLUE DOOR RENTALS", "1000.00", "OUT")
CLINIC_PAID = line("2026-03-09", "HILLTOP CLINIC", "200.00", "OUT")
HOUSING, HEALTHCARE = (CATEGORIES[of].account for of in (Category.HOUSING, Category.HEALTHCARE))


def answered(first: int) -> str:
    """The two payees, the larger one first, with indexes that count from `first`."""
    said = (Category.HOUSING, Category.HEALTHCARE)
    return json.dumps([{"index": first + place, "category": of.value, "why": "x"} for place, of in enumerate(said)])


def booked_as(model: Model, *judges: str):
    read = model.read(statement(account([RENT_PAID, CLINIC_PAID])))
    booked = book(read, model=model, judges=judges)
    holds(booked, model, accounts=1, rows=2, closing={})
    return booked


def test_answers_that_count_from_1_give_no_payee_the_category_of_another(model: Model) -> None:
    booked = booked_as(model, answered(1), answered(1), answered(1))

    assert booked.on(HOUSING) == 0  # both are to confirm
    assert booked.on(HEALTHCARE) == 0


def test_answers_that_count_from_1_do_not_outvote_one_that_counts_from_0(model: Model) -> None:
    booked = booked_as(model, answered(1), answered(0), answered(1))

    assert (booked.on(HOUSING), booked.on(HEALTHCARE)) == (1000, 200)


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="code cannot tell: an answer from 1 that leaves out its last payee reads as one from 0 that skips its first",
)
def test_an_answer_that_counts_from_1_and_leaves_out_its_last_payee(model: Model) -> None:
    short = json.dumps([{"index": 1, "category": Category.HOUSING.value, "why": "x"}])  # of the rent, the first payee

    booked = booked_as(model, short, short, short)

    assert booked.on(HOUSING) == 0  # the clinic is booked as housing
