"""What no record says, told apart by why: days that no file covers, or a statement whose rows do not reach the balance
that it prints (`book`, `Side.ON_STATEMENT`). The drill-downs keep the two apart, as the statements do."""

from collections.abc import Iterable

from wealth_book import ledger
from wealth_book.reporting.books import Books
from wealth_book.reporting.unexplained import Found, of_balances, of_securities, of_statements


def found_in(books: Books, entries: Iterable[ledger.Entry], start, end) -> list[tuple[Found, bool]]:
    """Each thing that no record says of `start` to `end`, with whether it is of a statement that does not add up.
    `entries`: those of these days."""
    entries = list(entries)
    of_days = [*of_balances(books, entries), *(of for of in of_securities(books, end) if of.day >= start)]
    return [*((of, False) for of in of_days), *((of, True) for of in of_statements(books, entries))]
