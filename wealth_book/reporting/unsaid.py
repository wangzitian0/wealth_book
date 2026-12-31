"""What no record says, told apart by why: days that no file covers, or a statement whose rows do not reach the balance
that it prints (`book`, `Side.ON_STATEMENT`). The statements add the two up; the drill-downs keep them apart."""

from collections.abc import Iterable
from uuid import UUID

from wealth_book import book, ledger
from wealth_book.reporting.books import Books
from wealth_book.reporting.unexplained import Found, of_balances, of_securities


def on_statement(books: Books, user_id: UUID, entry: ledger.Entry) -> bool:
    return any(
        line.account_id == book.on_statement_account(user_id, books.base, line.currency).id for line in entry.lines
    )


def found_in(books: Books, user_id: UUID, entries: Iterable[ledger.Entry], start, end) -> list[tuple[Found, bool]]:
    """Each thing that no record says of `start` to `end`, with whether it is of a statement that does not add up.
    `entries`: those of these days."""
    found = [*of_balances(books, entries), *(of for of in of_securities(books, end) if of.day >= start)]
    return [(of, of.entry is not None and on_statement(books, user_id, of.entry)) for of in found]
