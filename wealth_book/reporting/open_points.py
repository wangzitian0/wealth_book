"""What is open, as one list: what `book.to_confirm` lists, then the securities that have no value.

The pages, the count beside them, the chat and a package read this list, so that nothing is left out of a total
without being said somewhere.
"""

from datetime import date
from uuid import UUID

from wealth_book import book, portfolio
from wealth_book.platform import users
from wealth_book.platform.database import session


async def _unpriced(user_id: UUID, day: date) -> list[book.Point]:
    """One point for each security that no list and no price gives a value on the day: it is in no total."""
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
    held = portfolio.positions(await portfolio.load(user_id), day, base)
    found = {of.symbol or of.name: of.file_id for of in held if of.value is None}
    return [book.Point("holding", name, file_id=file_id) for name, file_id in sorted(found.items())]


async def open_points(user_id: UUID, day: date | None = None) -> list[book.Point]:
    """The files that could not be read, the money that is to be confirmed, most first, the accounts of which nobody
    knows what kind they are, and the securities without a value on the day, else today."""
    return [*await book.to_confirm(user_id), *await _unpriced(user_id, day or date.today())]
