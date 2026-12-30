"""The second look at a page may put rows right. It may not rewrite a printed balance that was read already."""

from through_the_books import RENT, SALARY, Model, account, book, holds, statement

# The rent is missed: the rows do not reach the closing balance, so the balances are read alone and the page again.
SHORT = statement(account([SALARY], "10000.00", "14000.00"))
BALANCES = statement(account([], "10000.00", "14000.00"))


def test_the_second_look_cannot_change_a_closing_balance_so_that_the_rows_reach_it(model: Model) -> None:
    fitted = statement(account([SALARY], "10000.00", "15000.00"))
    read = model.read(SHORT, balances=BALANCES, again=(fitted,))

    booked = book(read)

    holds(booked, model, accounts=1, rows=1, closing={"4417": "14000"})
    assert booked.on_own("4417") == 14000
    [difference] = booked.differences  # the missing rent shows
    assert (difference.amount, difference.money_in) == (1000, False)


def test_the_second_look_puts_a_lost_row_back(model: Model) -> None:
    read = model.read(SHORT, balances=BALANCES, again=(statement(account([SALARY, RENT], "10000.00", "14000.00")),))

    booked = book(read)

    holds(booked, model, accounts=1, rows=2, closing={"4417": "14000"})
    assert booked.differences == []
    assert model.asked == ["first", "balances", "again"]
