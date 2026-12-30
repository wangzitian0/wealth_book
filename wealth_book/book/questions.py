"""What a file does not say and a person is asked: the currency of its amounts, and which account it is."""

import sys
from collections.abc import Sequence
from enum import StrEnum
from uuid import UUID

from sqlalchemy import select

from wealth_book import extraction
from wealth_book.book.books import FileAccountRow, booked_files
from wealth_book.platform.database import session


class Question(StrEnum):
    CURRENCY = "currency"  # the file names none, so the base currency was taken: confirm or change it
    ACCOUNT = "which_account"  # neither the file nor the others say which account it is


def _of_no_known_account(found: Sequence[FileAccountRow], headers: Sequence[extraction.FileHeader]) -> set[UUID]:
    """The files that are in an account for want of better: several could be it, or the file names no number and no
    bank. A person's word on the account ends the question, and a receipt names no account."""
    answered = {header.account_id for header in headers if header.beside or header.receipt}
    return {row.file_id for row in found if row.how == "unsure" and row.reading_account_id not in answered}


async def questions(user_id: UUID) -> dict[UUID, list[Question]]:
    """The open questions of each file that is in the books."""
    booked = await booked_files(user_id)
    headers = await extraction.headers(user_id)
    # Until every file is in the books, one to come may say which account an earlier one is of.
    files = await extraction.list_files(user_id, limit=sys.maxsize, offset=0)
    unknown: set[UUID] = set()
    if all(of.id in booked for of in files):
        query = select(FileAccountRow).where(FileAccountRow.user_id == user_id)
        async with session() as db:
            unknown = _of_no_known_account(list(await db.scalars(query)), headers)
    unsaid = {header.file_id for header in headers if header.currency_unsaid}
    asked = {}
    for file in files:
        of = [Question.CURRENCY] * (file.id in unsaid) + [Question.ACCOUNT] * (file.id in unknown)
        if of and file.id in booked:
            asked[file.id] = of
    return asked
