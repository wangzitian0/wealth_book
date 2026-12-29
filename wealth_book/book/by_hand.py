"""What a person types into the books, and takes back."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from wealth_book import ledger, pricing
from wealth_book.book import books, typed
from wealth_book.platform import users
from wealth_book.platform.database import session
from wealth_book.platform.errors import Invalid, NotFound


@dataclass(frozen=True)
class NewLine:
    account_id: UUID
    direction: ledger.Direction
    amount: Decimal
    rate: Decimal | None = None  # of one unit of the account's currency in the base currency


async def _base_of(user_id: UUID) -> str:
    async with session() as db:
        return (await users.settings_of(db, user_id)).base_currency


async def _rate_of(user_id: UUID, base: str, currency: str, day: date) -> Decimal | None:
    if currency == base:
        return None
    await pricing.fetch_missing(user_id, base, {currency: {day}})
    async with session() as db:
        rates = await pricing.stored_rates(db, user_id, base)
    return pricing.rate_of(rates.get(currency), day)


async def _speak_of(db: AsyncSession, user_id: UUID, account: ledger.Account, files: Sequence[UUID]) -> None:
    """Keep what an account is, so that it is there also when no file gives rise to it."""
    query = select(typed.AccountWord.id).where(
        typed.AccountWord.user_id == user_id, typed.AccountWord.account_id == account.id
    )
    if await db.scalar(query) is None:
        db.add(
            typed.AccountWord(
                user_id=user_id,
                account_id=account.id,
                made=False,
                type=account.type.value,
                currency=account.currency,
                known_as=account.name,
                nature=None if account.nature is None else account.nature.value,
                category=account.category,
                file_id=files[0] if files else None,
            )
        )


async def type_entry(user_id: UUID, day: date, memo: str, lines: Sequence[NewLine]) -> UUID:
    """Keep the entry that a person typed, and book anew. Its debits equal its credits."""
    base = await _base_of(user_id)
    accounts = {account.id: account for account in await ledger.accounts(user_id)}
    if any(line.account_id not in accounts for line in lines):
        raise NotFound("There is no such account of yours")
    typed_lines = []
    for line in lines:
        currency = accounts[line.account_id].currency
        rate = None if currency == base else line.rate or await _rate_of(user_id, base, currency, day)
        typed_lines.append(ledger.Line(line.account_id, line.direction, line.amount, currency, rate))
    entry_id = uuid4()
    if not ledger.balanced(ledger.Entry(entry_id, day, memo, entry_id, base, tuple(typed_lines), typed=True)):
        raise Invalid(f"The debits and credits of the entry of {day} differ")
    files = await books.files_of_accounts(user_id)
    async with session() as db:
        for account_id in {line.account_id for line in lines}:
            await _speak_of(db, user_id, accounts[account_id], files.get(account_id, ()))
        db.add(typed.TypedEntry(id=entry_id, user_id=user_id, day=day, memo=memo, base_currency=base))
        await db.flush()
        for position, line in enumerate(typed_lines, start=1):
            db.add(
                typed.TypedLine(
                    entry_id=entry_id,
                    position=position,
                    account_id=line.account_id,
                    direction=line.direction.value,
                    amount=line.amount,
                    currency=line.currency,
                    rate=line.rate,
                )
            )
    await books.rebuild(user_id)
    return entry_id


async def void_entry(user_id: UUID, entry_id: UUID, reason: str) -> None:
    """Take an entry that a person typed out of the books. It stays, with why. One that files say is not voided."""
    async with session() as db:
        entry = await db.get(typed.TypedEntry, entry_id)
        if entry is None or entry.user_id != user_id:
            raise NotFound("There is no entry of yours with this id that you typed")
        if entry.void_reason is None:
            entry.void_reason = reason
    await books.rebuild(user_id)


async def voided(user_id: UUID) -> list[tuple[ledger.Entry, str]]:
    """The voided entries with why, the newest day first."""
    async with session() as db:
        found = await typed.hands(db, user_id, voided=True)
    return [
        (
            ledger.Entry(
                of.id,
                of.day,
                of.memo,
                of.id,
                of.base_currency,
                tuple(ledger.Line(at.account_id, at.direction, at.amount, at.currency, at.rate) for at in of.lines),
                typed=True,
            ),
            of.void_reason,
        )
        for of in reversed(found)
    ]
