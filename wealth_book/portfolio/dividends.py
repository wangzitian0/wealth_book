"""Dividends and the tax that was withheld from them.

A statement lists what arrived: a dividend less its tax, and not always of which security. A person says what was
withheld, from the advice that came with it, or which security paid. That word is its own record, and no row and no entry of the books is changed by it: the reports get one more
balanced entry, the tax as an expense and as that much more dividend income. So income is the gross dividend, and the
cash is what arrived.

The word names the payment as a statement lists it (day, currency and amount), so it holds in any order of upload and
when the file is read again.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4, uuid5

from sqlalchemy import Numeric, String, UniqueConstraint, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book import book, ledger
from wealth_book.money import Currency
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, owned, session
from wealth_book.platform.errors import Invalid


class WithheldRow(IdMixin, OwnedMixin, Base):
    __tablename__ = "withheld_taxes"
    __table_args__ = (UniqueConstraint("user_id", "day", "currency", "net", "security"),)

    day: Mapped[date]
    currency: Mapped[str] = mapped_column(String(3))
    net: Mapped[Decimal] = mapped_column(Numeric(19, 4))  # what arrived
    tax: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    security: Mapped[str]  # that paid it, where the person says; else empty
    entry_id: Mapped[UUID | None]  # the typed entry that takes in a payment that the person recorded


@dataclass(frozen=True)
class Dividend:
    day: date
    currency: str
    net: Decimal  # what arrived
    tax: Decimal  # zero: nothing is said to be withheld
    security: str  # empty: not said
    record_id: UUID | None  # of the person's word; None: there is none
    entry: ledger.Entry | None  # of the books; None: no file lists such a payment
    line: ledger.Line | None = None  # of the entry: its dividend income
    recorded: bool = False  # True: the person recorded the payment, and taking the word back takes its money too

    @property
    def gross(self) -> Decimal:
        return self.net + self.tax


async def _kept_under(user_id: UUID, day: date, currency: str, net: Decimal) -> date:
    """The day under which what was said of this payment is kept. A payment that a person recorded takes the day of the
    statement that lists it, and what they said of it stays under the day that they gave."""
    query = select(WithheldRow).where(WithheldRow.user_id == user_id, WithheldRow.currency == currency)
    async with session() as db:
        records = list(await db.scalars(query.where(WithheldRow.net == net)))
    recorded = {of.entry_id: of.day for of in records if of.entry_id}
    if not recorded or any(of.day == day for of in records):
        return day
    _, entries = await ledger.journal(user_id)
    return next((recorded[entry.id] for entry in entries if entry.day == day and entry.id in recorded), day)


async def put_withheld(
    user_id: UUID, day: date, currency: str, net: Decimal, tax: Decimal | None, security: str
) -> None:
    """Keep what a person says of a dividend: what was withheld, which security paid it, or both. Said again of the
    same payment, it is corrected, also where only the second time names the security."""
    currency = Currency(currency).code
    if tax is None and not security:
        raise Invalid("Say what was withheld from the dividend, or which security paid it")
    day = await _kept_under(user_id, day, currency, net)
    payment = (WithheldRow.user_id == user_id, WithheldRow.day == day, WithheldRow.currency == currency)
    payment += (WithheldRow.net == net,)
    async with session() as db:
        if not security:  # a tax that is typed without the name is of the payment that only has a name
            untaxed = select(WithheldRow.security).where(*payment, WithheldRow.tax == 0).limit(1)
            security = await db.scalar(untaxed) or ""
        # A name that is added to what was said of a payment is a correction of it, not word of a second payment.
        elif not await db.scalar(select(WithheldRow.id).where(*payment, WithheldRow.security == security)):
            await db.execute(update(WithheldRow).where(*payment, WithheldRow.security == "").values(security=security))
        row = insert(WithheldRow).values(
            id=uuid4(), user_id=user_id, day=day, currency=currency, net=net, tax=tax or 0, security=security
        )
        keys = ["user_id", "day", "currency", "net", "security"]
        await db.execute(
            row.on_conflict_do_update(index_elements=keys, set_={"tax": tax})
            if tax
            else row.on_conflict_do_nothing(index_elements=keys)
        )


async def record_dividend(
    user_id: UUID,
    day: date,
    currency: str,
    gross: Decimal,
    tax: Decimal | None,
    security: str,
    account_id: UUID | None,
) -> None:
    """A dividend that a person records, also one that no file lists. What arrived, the gross less the tax, is taken
    onto the account that received it, and the tax and the security are kept as said of that payment. Recorded again,
    it is the same payment; a file that lists it on that account counts it once."""
    currency, net = Currency(currency).code, gross - (tax or 0)
    if net <= 0:
        raise Invalid("The tax that was withheld is less than the gross dividend")
    day = await _kept_under(user_id, day, currency, net)
    payment = (WithheldRow.user_id == user_id, WithheldRow.day == day, WithheldRow.currency == currency)
    payment += (WithheldRow.net == net, WithheldRow.security == security)
    async with session() as db:
        entry_id = await db.scalar(select(WithheldRow.entry_id).where(*payment))
    if entry_id is None or entry_id in {entry.id for entry, _ in await book.voided(user_id)}:
        entry_id = await book.type_dividend(user_id, day, f"Dividend {security}", account_id, currency, net)
    await put_withheld(user_id, day, currency, net, tax, security)
    async with session() as db:
        await db.execute(update(WithheldRow).where(*payment).values(entry_id=entry_id))


async def delete_withheld(user_id: UUID, record_id: UUID) -> None:
    """Take away what was said of a payment, and with it the money of one that the person recorded."""
    async with session() as db:
        record = await owned(db, WithheldRow, record_id, user_id)
        entry_id = record.entry_id
        await db.delete(record)
    if entry_id:
        await book.void_entry(user_id, entry_id, "The dividend was deleted")


def _is_dividend(line: ledger.Line, accounts: Mapping[UUID, ledger.Account]) -> bool:
    return (
        line.category == book.Category.INVESTMENT_INCOME
        and line.direction is ledger.Direction.CREDIT
        and accounts[line.account_id].type is ledger.AccountType.INCOME
    )


async def dividends(
    user_id: UUID, accounts: Mapping[UUID, ledger.Account], entries: Sequence[ledger.Entry]
) -> list[Dividend]:
    """The dividends of these entries, each with what a person said of it, and the words that no entry answers."""
    async with session() as db:
        records = list(await db.scalars(select(WithheldRow).where(WithheldRow.user_id == user_id)))
    records.sort(key=lambda of: (of.security, str(of.id)))
    paid = [(entry, line) for entry in entries for line in entry.lines if _is_dividend(line, accounts)]
    # What was said of a payment that the person recorded is of the entry that they recorded, on whatever day it is now.
    recorded_as = {of.entry_id: of for of in reversed(records) if of.entry_id}
    said_of = {
        at: recorded_as[entry.id]
        for at, (entry, line) in enumerate(paid)
        if entry.id in recorded_as
        and (recorded_as[entry.id].currency, recorded_as[entry.id].net) == (line.currency, line.amount)
    }
    taken = {of.id for of in said_of.values()}
    waiting: defaultdict[tuple, list[WithheldRow]] = defaultdict(list)
    for of in records:
        if of.id not in taken:
            waiting[of.day, of.currency, of.net].append(of)
    found = []
    for at, (entry, line) in enumerate(paid):
        queue = waiting[entry.day, line.currency, line.amount]
        said = said_of.get(at) or (queue.pop(0) if queue else None)
        tax, security, record_id = (said.tax, said.security, said.id) if said else (Decimal(0), "", None)
        recorded = bool(said and said.entry_id)
        found.append(Dividend(entry.day, line.currency, line.amount, tax, security, record_id, entry, line, recorded))
    found += [
        Dividend(of.day, of.currency, of.net, of.tax, of.security, of.id, None, recorded=bool(of.entry_id))
        for queue in waiting.values()
        for of in queue
    ]
    return found


async def with_withheld_tax(
    user_id: UUID, accounts: Mapping[UUID, ledger.Account], entries: Sequence[ledger.Entry]
) -> tuple[dict[UUID, ledger.Account], list[ledger.Entry]]:
    """The accounts and entries of the books, and those of the tax that was withheld from their dividends."""
    accounts, extra = dict(accounts), []
    for of in await dividends(user_id, accounts, entries):
        if of.entry is None or not of.tax:
            continue
        key = uuid5(user_id, f"withheld {of.currency}")
        accounts[key] = ledger.Account(
            key, ledger.AccountType.EXPENSE, None, "Expense - Dividend Withholding Tax", of.currency, True
        )
        lines = (
            ledger.Line(key, ledger.Direction.DEBIT, of.tax, of.currency, of.line.rate, book.Category.INCOME_TAX.value),
            ledger.Line(
                of.line.account_id, ledger.Direction.CREDIT, of.tax, of.currency, of.line.rate, of.line.category
            ),
        )
        memo = f"Tax withheld from {of.security or of.entry.memo}"
        entry_id = uuid5(of.entry.id, f"withheld {of.record_id}")
        extra.append(ledger.Entry(entry_id, of.day, memo, of.entry.source_id, of.entry.base_currency, lines))
    return accounts, sorted([*entries, *extra], key=lambda entry: entry.day)
