"""One account over pages that two calls read, its number misread by one of them."""

import pytest
from through_the_books import RENT, SALARY, Model, account, book, holds, statement

MISREAD = "999-000-4411"


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (account([SALARY], "10000.00", None), account([RENT], None, "14000.00", number=MISREAD)),
        (account([SALARY], "10000.00", "14000.00"), account([RENT], number=MISREAD)),
    ],
    ids=["opening on the first pages, closing on the last", "both balances on the first pages"],
)
def test_a_misread_number_makes_no_second_account_where_the_sum_shows_it(model: Model, first, second) -> None:
    read = model.read(statement(first), statement(second))

    booked = book(read)

    holds(booked, model, accounts=1, rows=2, closing={"4417": "14000"})
    assert booked.on_own("4417") == 14000
    assert booked.differences == []


def test_two_accounts_whose_numbers_differ_in_one_digit_stay_two_where_the_sum_does_not_show_one(model: Model) -> None:
    first = statement(account([SALARY], "10000.00", None))
    second = statement(account([RENT], None, "9999.00", number=MISREAD))

    read = model.read(first, second)

    assert sorted(of.number for of in read) == ["4411", "4417"]


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="code cannot tell: with no printed balance, a misread number reads as that of another account",
)
def test_a_misread_number_without_any_balance(model: Model) -> None:
    read = model.read(statement(account([SALARY])), statement(account([RENT], number=MISREAD)))

    holds(book(read), model, accounts=1, rows=2, closing={})
