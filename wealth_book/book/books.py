"""All steps for one user: read the rows, say which are one event, say what each was, and make the entries follow."""

from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4, uuid5

from sqlalchemy import ForeignKey, Numeric, String, delete, func, insert, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book import extraction, ledger, llm, pricing
from wealth_book.book import matches, payers, twins, typed, words
from wealth_book.book.accounts import Listing, OwnAccount, Printed, bank_of, own_accounts
from wealth_book.book.categories import CATEGORIES, OWN_MOVE, Category
from wealth_book.book.omitted import Omitted, closed_out, omitted
from wealth_book.book.postings import Book, Broker, Entry, Line, Named, Side, cash_of, evidence_of
from wealth_book.book.resolution import (
    NAMESPACE,
    Event,
    Held,
    Part,
    Row,
    TypedMove,
    Word,
    events_of,
    from_withdrawals,
    held,
    judge,
    may_be,
    move_of,
    of_several,
    one_payment,
    or_elsewhere,
    pair_transfers,
    payer,
    payer_of,
    read_wrong,
    signed,
    speaks,
    stood_for,
    word_on,
)
from wealth_book.book.words import Aspect, New, Said
from wealth_book.extraction.table import name_key
from wealth_book.ledger import AccountType, Direction, Nature
from wealth_book.platform import users
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, session
from wealth_book.platform.errors import Invalid, NotFound

ZERO, ONE_DAY = Decimal(0), timedelta(days=1)
_JUDGED = "judged by the model: "  # how the reason of a row begins that the model attached to a record


class ResolutionRow(OwnedMixin, Base):
    """The event that a row is of. It is worked out from all rows, so it is replaced and never repaired."""

    __tablename__ = "resolutions"

    row_id: Mapped[UUID] = mapped_column(ForeignKey("source_rows.id", ondelete="CASCADE"), primary_key=True)
    account_id: Mapped[UUID]  # the own account
    event_id: Mapped[UUID]
    other_event_id: Mapped[UUID | None]  # the other side of a transfer, on another own account
    reason: Mapped[str]
    typed_id: Mapped[UUID | None]  # the entry that a person typed and that stands for this event
    transaction_id: Mapped[UUID]  # the transaction of the ledger that the event is booked in
    said_by: Mapped[str]  # who said what it is: "person" of it, a person of its "payer", "model", or "" for nobody


OFFERED = 5  # of the other lines that a record which waits can be, how many a person is shown


class HeldRow(IdMixin, OwnedMixin, Base):
    """A note or a receipt that is not counted until a person answers. Worked out again each time."""

    __tablename__ = "held_records"

    transaction_id: Mapped[UUID]  # the transaction that waits: it has no line
    why: Mapped[str]  # one of those that `resolution.Held` names
    receipt: Mapped[bool]  # it is a receipt, not something that a person typed
    memo: Mapped[str]
    account_id: Mapped[UUID]
    day: Mapped[date]
    money_in: Mapped[bool]
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    row_id: Mapped[UUID | None]  # the line that it may be
    may_be: Mapped[list[str]] = mapped_column(JSONB)  # the ids of the other lines that a person may say it is


class OmittedRow(IdMixin, OwnedMixin, Base):
    """A balance that a later statement of its number leaves out (`omitted`). Worked out again each time."""

    __tablename__ = "omitted_balances"

    account_id: Mapped[UUID]
    currency: Mapped[str] = mapped_column(String(3))
    balance: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    listed_until: Mapped[date]
    statement_end: Mapped[date]
    file_id: Mapped[UUID]  # of the statement that leaves it out
    state: Mapped[str]  # "ask", "still" or "closed"
    by_total: Mapped[bool]


class FileAccountRow(IdMixin, OwnedMixin, Base):
    """Which own account a file is of, and how that is known. Worked out again each time."""

    __tablename__ = "file_accounts"

    file_id: Mapped[UUID] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), index=True)
    reading_account_id: Mapped[UUID]
    account_id: Mapped[UUID]
    holder_id: Mapped[UUID]  # the account whatever its currency
    currency: Mapped[str] = mapped_column(String(3))
    how: Mapped[str]
    name: Mapped[str]  # that the file gives the balance; empty where it names none


class BookedFile(OwnedMixin, Base):
    """A file whose reading the job has taken into the books."""

    __tablename__ = "booked_files"

    file_id: Mapped[UUID] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), primary_key=True)


@dataclass(frozen=True)
class Resolution:
    row_id: UUID
    account_id: UUID
    event_id: UUID
    other_event_id: UUID | None
    reason: str
    typed_id: UUID | None
    transaction_id: UUID
    said_by: str


@dataclass(frozen=True)
class Holder:
    """An own account as one that holds securities: whatever the currencies of its ledger accounts."""

    id: UUID
    name: str
    confirmed: bool
    account_ids: Mapping[str, UUID]  # its account of the ledger in each currency that it has


@dataclass(frozen=True)
class Read:
    """What the files of a user say, as the books take it."""

    listings: list[Listing]
    rows: list[Row]  # without their own accounts
    subjects: dict[UUID, str]  # by row: what a word on its movement is kept under
    merged: Mapping[UUID, UUID] = field(default_factory=dict)  # by an account that a person merged: into which one
    # What a person said of the name that a file gives a balance (`Aspect.FILED`), by file id, currency and name.
    filed: Mapping[tuple[str, str, str], str] = field(default_factory=dict)
    answers: Mapping[UUID, str] = field(default_factory=dict)  # by account: "still" or "closed" (`Aspect.OMITTED`)


async def _read(user_id: UUID) -> Read:
    # In this order: a row of a reading that lands between the two waits for the job of that file.
    headers = await extraction.headers(user_id)
    rows = await extraction.rows(user_id, limit=None, offset=0)
    return read_of(headers, rows, await extraction.earlier_rows(user_id))


async def _read_as_said(user_id: UUID) -> tuple[Read, list[Said]]:
    """The rows as a person put them right, and every word that holds."""
    holding = await words.holding(user_id)
    return put_right(await _read(user_id), holding), holding


def put_right(read: Read, holding: Sequence[Said]) -> Read:
    """The rows with what a person said of single movements: struck out, a movement of its own, another amount or day,
    split over several categories. Balances and accounts are still told by what the files print."""
    put: defaultdict[str, dict[Aspect, Said]] = defaultdict(dict)
    for of in holding:
        put[of.subject][of.aspect] = of
    merged = {
        UUID(of.subject.removeprefix("account ")): UUID(of.value)
        for of in holding
        if of.aspect is Aspect.MERGED_ACCOUNT
    }
    rows = []
    for row in read.rows:
        said = put.get(read.subjects[row.id])
        if said:
            changes: dict = {"void": Aspect.VOID in said, "alone": Aspect.ALONE in said}
            if of := said.get(Aspect.AMOUNT):
                changes["amount"] = Decimal(of.value)
            if of := said.get(Aspect.DAY):
                changes["on"] = date.fromisoformat(of.value)
            if of := said.get(Aspect.MERGE):
                changes["joins"] = of.value
            if of := said.get(Aspect.CASH):
                changes["cash"] = UUID(of.value)
            if of := said.get(Aspect.SPLIT):
                changes["split"] = tuple(
                    Part(Category(part["category"]), Decimal(part["amount"]), part["account"]) for part in of.value
                )
            row = replace(row, **changes)
        rows.append(row)
    filed = {
        tuple(of.subject.removeprefix("filed ").split("|", 2)): of.value for of in holding if of.aspect is Aspect.FILED
    }
    answers = {UUID(of.subject.removeprefix("account ")): of.value for of in holding if of.aspect is Aspect.OMITTED}
    return replace(read, rows=rows, merged=merged, filed=filed, answers=answers)


def _can_be_booked(of: extraction.RowState) -> bool:
    return of.date is not None and of.direction is not None and bool(of.amount)


def unbooked(found: Sequence[extraction.RowState]) -> list[extraction.RowState]:
    """The rows that may be money and make no entry, for a person to look at: one lacks its day, its amount or its
    direction. A row of nothing moves nothing. A line that only states a balance is no movement, and neither is a line
    of an export without a day: that is its total, its limit or a note."""
    return [
        of
        for of in found
        if not _can_be_booked(of)
        and of.amount != 0
        and not (of.amount is None and of.direction is None and of.balance_after is not None)
        and not (of.cells and of.date is None)
    ]


def _aligned(
    before: Sequence[extraction.RowState], after: Sequence[extraction.RowState]
) -> dict[UUID, extraction.RowState]:
    """Which row of an earlier reading of a file each row of a later one is, by the id of the later one: by the day,
    the amount and the balance after it first, the rest by their place in the file."""
    found: dict[UUID, extraction.RowState] = {}
    taken = set[UUID]()
    for key in (lambda of: (of.date, of.direction, of.amount, of.balance_after), lambda of: of.position):
        open_: defaultdict[object, list[extraction.RowState]] = defaultdict(list)
        for of in before:
            if of.id not in taken:
                open_[key(of)].append(of)
        for of in after:
            if of.id not in found and open_.get(key(of)):
                found[of.id] = open_[key(of)].pop(0)
                taken.add(found[of.id].id)
    return found


def _first_read(
    found: Sequence[extraction.RowState], earlier: Mapping[UUID, Sequence[Sequence[extraction.RowState]]]
) -> dict[UUID, extraction.RowState]:
    """By row of a file that was read again: what its movement was read as the first time. What a person said of the
    movement is kept under that, so it holds when a later reading takes another day, amount or text."""
    latest: defaultdict[UUID, list[extraction.RowState]] = defaultdict(list)
    for of in found:
        latest[of.file_id].append(of)
    first: dict[UUID, extraction.RowState] = {}
    for file_id, readings in earlier.items():
        before, was = readings[0], {of.id: of for of in readings[0]}
        for after in (*readings[1:], latest[file_id]):
            same = _aligned(before, after)
            was = {of.id: was[same[of.id].id] if of.id in same else of for of in after}
            before = after
        first |= was
    return first


def read_of(
    headers: Sequence[extraction.FileHeader],
    found: Sequence[extraction.RowState],
    earlier: Mapping[UUID, Sequence[Sequence[extraction.RowState]]] = {},  # of files that were read more than once
) -> Read:
    """Every row that says a day, a direction and an amount; a currency that a file leaves out is the one that was
    taken at its upload."""
    # Files are read side by side: rows may be of a reading that the headers do not list yet.
    listed = {header.account_id for header in headers}
    taken = {header.account_id: header.taken_currency for header in headers}
    beside = {of.id: of.balance_after for of in found}
    rows, unsaid = [], set[UUID]()
    for of in found:
        if of.account_id not in listed or not _can_be_booked(of):
            continue
        if of.currency is None:
            unsaid.add(of.account_id)
        rows.append(
            Row(
                id=of.id,
                file_id=of.file_id,
                reading_account_id=of.account_id,
                on=of.date,
                money_in=of.direction == "in",
                amount=of.amount,
                currency=of.currency or taken[of.account_id],
                text=of.text,
                position=of.position,
                party=of.party,
                memo=of.memo,
                picture=of.picture,
            )
        )
    of_listing: defaultdict[tuple[UUID, str], list[Row]] = defaultdict(list)
    for row in rows:
        of_listing[(row.reading_account_id, row.currency)].append(row)
    order = {file_id: place for place, file_id in enumerate(dict.fromkeys(header.file_id for header in headers))}
    currencies_of: defaultdict[UUID, set[str]] = defaultdict(set)
    for account_id, currency in of_listing:
        currencies_of[account_id].add(currency)
    listings = []
    for header in headers:
        ends: defaultdict[str, dict] = defaultdict(dict)
        for balance in header.balances:
            ends[balance.currency or header.taken_currency][balance.kind] = balance
        currencies = set(currencies_of[header.account_id])
        if header.listed is not None and header.listed.holdings:
            ends = {
                currency: found
                for currency, found in ends.items()
                if _is_cash(
                    found,
                    of_listing.get((header.account_id, currency), []),
                    [
                        of.value
                        for of in header.listed.holdings
                        if (of.currency or header.taken_currency) == currency and of.value
                    ],
                )
            }
        currencies |= {currency for currency, found in ends.items() if _printed(found, []) is not None}
        if header.listed is not None and not currencies:  # holdings only: the account is there, and moves nothing
            currencies = {next((of.currency for of in header.listed.holdings if of.currency), header.taken_currency)}
        for currency in sorted(currencies):
            own = of_listing.get((header.account_id, currency), [])
            listings.append(
                Listing(
                    reading_account_id=header.account_id,
                    currency=currency,
                    file_id=header.file_id,
                    order=order[header.file_id],
                    number=header.account,
                    institution=header.institution,
                    card=header.card,
                    beside=header.beside,
                    said_account=header.said_account,
                    rows=tuple((row.on, row.amount if row.money_in else -row.amount) for row in own),
                    printed=_printed(ends.get(currency, {}), own, _beside(own, beside, header.card)),
                    currency_said=header.account_id not in unsaid,
                    holds=header.listed is not None,
                    receipt=header.receipt,
                    name=header.name or "",
                    total=header.total,
                    total_currency=header.total_currency,
                    export=header.export,
                )
            )
    return Read(listings, rows, _subjects(rows, _first_read(found, earlier)))


def _is_cash(ends: dict, rows: Sequence[Row], held: Sequence[Decimal]) -> bool:
    """Whether the printed balances of a file that lists holdings are money. Such a file often prints the total of the
    account where a bank prints its balance, so its own figures have to show it: both balances are printed, the rows
    lead from one to the other, and the closing one is not the total of what is held."""
    opening, closing = ends.get("opening"), ends.get("closing")
    if opening is None or closing is None or (held and closing.amount == sum(held)):
        return False
    return opening.amount + sum(row.amount if row.money_in else -row.amount for row in rows) == closing.amount


def _printed(ends: dict, rows: Sequence[Row], worked: tuple[Decimal, Decimal] | None = None) -> Printed | None:
    """Both balances and the days that they are of; a day that is not printed is that of the first or last row, or of
    the other balance.

    A balance that the file prints is never replaced. `worked` stands for one that it does not print; where there is
    none and the file prints one balance, the other is what the rows lead from or to.
    """
    opening, closing = ends.get("opening"), ends.get("closing")
    if worked is None and opening is None and closing is None:
        return None
    days = sorted(row.on for row in rows)
    start = opening.on if opening and opening.on else (days[0] if days else closing and closing.on)
    end = closing.on if closing and closing.on else (days[-1] if days else opening and opening.on)
    if start is None or end is None:
        return None
    if worked is None:
        moved = sum((row.amount if row.money_in else -row.amount for row in rows), ZERO)
        worked = (
            opening.amount if opening else closing.amount - moved,
            closing.amount if closing else opening.amount + moved,
        )
    return Printed(start, end, opening.amount if opening else worked[0], closing.amount if closing else worked[1])


def _beside(rows: Sequence[Row], after: Mapping[UUID, Decimal | None], card: bool) -> tuple[Decimal, Decimal] | None:
    """The balance before the first row and after the last one, from the balances that stand beside the rows.

    Many exports print no other balance. A list may have the newest row first, and a card may print what is owed: of
    these readings, the one under which most steps from one printed balance to the next add up is taken. None: no row
    has a balance, fewer than half of the steps add up, or the balances of a card may be what can still be spent.
    """
    listed = sorted(rows, key=lambda row: row.position)
    if not any(after[row.id] is not None for row in listed):
        return None
    first, last = listed[0].on, listed[-1].on
    orders = [listed, listed[::-1]] if first == last else [listed[::-1] if first > last else listed]
    # What is read as printed comes before what is owed, so that it wins a tie.
    agree, steps, sign, opening, closing = max(
        (_walk(order, after, sign) for sign in (1, -1) for order in orders), key=lambda of: of[0]
    )
    if agree * 2 < steps:
        return None
    if card and max(opening, closing) > 0 and (sign > 0 or min(opening, closing) >= 0):
        return None
    return opening, closing


def _walk(
    rows: Sequence[Row], after: Mapping[UUID, Decimal | None], sign: int
) -> tuple[int, int, int, Decimal, Decimal]:
    """The rows in this order, with the printed balances times `sign`: agreeing steps, steps, `sign` and both ends."""
    agree = steps = 0
    since = Decimal(0)  # moved since the last printed balance
    opening = last = None
    for row in rows:
        since += row.amount if row.money_in else -row.amount
        if (printed := after[row.id]) is None:
            continue
        balance = sign * printed
        if last is None:
            opening = balance - since
        else:
            steps += 1
            agree += last + since == balance
        last, since = balance, Decimal(0)
    return agree, steps, sign, opening, last + since


def _name(account: OwnAccount, several: bool) -> str:
    """`several`: its number keeps more than one balance, so the name of this one is said too."""
    if account.receipts:
        return "Receipts"
    kind = "card" if account.card else "account"
    name = " ".join(filter(None, (account.institution, account.number))) or f"Unnamed {kind}"
    if several and (written := next((of.name for of in reversed(account.listings) if of.name), "")):
        name = f"{name} · {written}"
    return f"{name} (also {', '.join(account.also)})" if account.also else name


def _ledger_id(user_id: UUID, key: str) -> UUID:
    return uuid5(NAMESPACE, f"{user_id} account {key}")


# Each side that is not a category: the name, the type, what it is, and whether what is on it is to confirm.
_SIDES: dict[Side, tuple[str, AccountType, Nature | None, bool]] = {
    Side.IN_TRANSIT: ("Money in transit", AccountType.ASSET, Nature.IN_TRANSIT, True),
    Side.OUTSIDE: ("Own accounts outside these books", AccountType.ASSET, Nature.OUTSIDE, True),
    Side.CARD_BILL: ("Expense - Card Bills", AccountType.EXPENSE, None, True),
    Side.OPENING: ("Opening balances", AccountType.EQUITY, Nature.OPENING, True),
    Side.UNEXPLAINED: ("Unexplained, no file covers these days", AccountType.EXPENSE, Nature.UNEXPLAINED, False),
    Side.ON_STATEMENT: ("Unexplained on statements", AccountType.EXPENSE, Nature.UNEXPLAINED, False),
    Side.CONFIRM_INCOME: ("Income - To Confirm", AccountType.INCOME, None, False),
    Side.CONFIRM_EXPENSE: ("Expense - To Confirm", AccountType.EXPENSE, None, False),
    Side.FX_GAIN: ("Income - Exchange Differences", AccountType.INCOME, Nature.FX_GAIN, True),
    Side.FX_LOSS: ("Expense - Exchange Differences", AccountType.EXPENSE, Nature.FX_LOSS, True),
}


def _other_account(user_id: UUID, base: str, of: Side | Category | Named, currency: str) -> ledger.Account:
    """The account of a category, of a named one or of another side, one for each currency."""
    if isinstance(of, Side):
        key, (name, kind, nature, confirmed) = of.value, _SIDES[of]
    elif isinstance(of, Named):
        category = CATEGORIES[of.category]
        key, name, kind, nature, confirmed = f"{of.category} {of.name}", of.name, category.type, category.nature, True
    else:
        category = CATEGORIES[of]
        key, name, kind, nature, confirmed = of.value, category.account, category.type, category.nature, True
    account_id = _ledger_id(user_id, f"{key}:{currency}")
    return ledger.Account(account_id, kind, nature, name, currency, confirmed, _category(of))


def _category(of: UUID | Side | Category | Named) -> str | None:
    if isinstance(of, Named):
        return of.category.value
    if isinstance(of, Category):
        return of.value
    return Category.TO_CONFIRM.value if of in (Side.CONFIRM_INCOME, Side.CONFIRM_EXPENSE) else None


def opening_account(user_id: UUID, base: str, currency: str) -> ledger.Account:
    """The other side of an opening balance."""
    return _other_account(user_id, base, Side.OPENING, currency)


def on_statement_account(user_id: UUID, base: str, currency: str) -> ledger.Account:
    """The other side of what a printed balance says and the rows of its own statement do not reach."""
    return _other_account(user_id, base, Side.ON_STATEMENT, currency)


def to_confirm_account(user_id: UUID, base: str, money_in: bool, currency: str) -> ledger.Account:
    """The other side of money of which nobody has said what it was for."""
    return _other_account(user_id, base, Side.CONFIRM_INCOME if money_in else Side.CONFIRM_EXPENSE, currency)


def investments_account(user_id: UUID, base: str, currency: str) -> ledger.Account:
    """Where what was paid for securities stands when no account of a broker is told."""
    return _other_account(user_id, base, Category.INVESTMENT_TRADE, currency)


def brokerage_account(user_id: UUID, base: str, currency: str) -> ledger.Account:
    """Where money from a broker stands when no account is told to have received it."""
    key = _ledger_id(user_id, f"brokerage cash:{currency}")
    return ledger.Account(key, AccountType.ASSET, Nature.BANK, "Brokerage Cash", currency, True)


def dividends_account(user_id: UUID, base: str, currency: str) -> ledger.Account:
    """The income that a dividend is."""
    return _other_account(user_id, base, Category.INVESTMENT_INCOME, currency)


def locate(
    known: Sequence[typed.Known], own: Mapping[UUID, ledger.Account], files: Mapping[tuple[UUID, str], Sequence[UUID]]
) -> dict[UUID, UUID]:
    """Where each account that a person spoke of is now. A later file can give the account of a file another id: then
    it is the account of the file that was known of it, the one of the same name where that file is of several."""
    found = {}
    for of in known:
        candidates = [] if of.account_id in own else list(dict.fromkeys(files.get((of.file_id, of.currency), ())))
        named = [key for key in candidates if own[key].name == of.known_as] or candidates
        found[of.account_id] = named[0] if len(named) == 1 else of.account_id
    return found


def _nature(value: str | None) -> Nature | None:
    return None if value is None else Nature(value)


def _spoken_of(of: typed.Known, account_id: UUID) -> ledger.Account:
    """An account that a person spoke of and that no file gives rise to now."""
    return ledger.Account(account_id, of.type, _nature(of.nature), of.known_as, of.currency, True, of.category)


def _as_said(
    accounts: dict[UUID, ledger.Account], known: Sequence[typed.Known], now: Mapping[UUID, UUID]
) -> list[ledger.Account]:
    """The accounts with what a person said of them: their name, code and description, what they are and what they are
    part of, and whether they are still in use."""
    # One that a person made comes last: of a file that was said to be of it, its name is the one that holds.
    for of in sorted(known, key=lambda of: of.made):
        account = accounts.get(now[of.account_id])
        if account:
            parent = None if of.parent_id is None else now.get(of.parent_id, of.parent_id)
            accounts[account.id] = replace(
                account,
                name=of.name or (of.known_as if of.made else account.name),
                # A person's word over what the file or the category says, and the model's only where neither says one.
                nature=Nature(of.kind) if of.kind else account.nature or _nature(of.suggested_kind),
                parent_id=parent if parent in accounts else None,
                code=of.code or account.code,
                description=of.description or account.description,
                active=account.active if of.active is None else of.active,
            )
    return list(accounts.values())


def typed_entry(
    user_id: UUID,
    base: str,
    of: typed.Hand,
    rates: Mapping[str, Mapping[date, Decimal]],
    accounts: dict[UUID, ledger.Account],
    now: Mapping[UUID, UUID],
) -> ledger.Entry:
    """The entry of the books of what a person typed. `accounts` takes the account of an exchange difference."""

    def rate(line: typed.HandLine) -> Decimal | None:
        if line.currency == base:
            return None
        # A rate that the person typed stays, to the base currency of then; any other follows the closes of the day.
        if line.rate is not None and of.base_currency == base:
            return line.rate
        return pricing.rate_of(rates.get(line.currency), of.day)

    lines = []
    for line in of.lines:
        account_id = now.get(line.account_id, line.account_id)
        category = accounts[account_id].category if account_id in accounts else None
        lines.append(ledger.Line(account_id, line.direction, line.amount, line.currency, rate(line), category))
    entry = ledger.Entry(of.id, of.day, of.memo, of.id, base, tuple(lines), typed=True)
    # It balanced when it was typed. What other rates no longer let balance is an exchange difference.
    for unit, difference in ledger.differences(entry).items():
        if difference:
            side = Side.FX_GAIN if difference > 0 else Side.FX_LOSS
            account = _other_account(user_id, base, side, unit)
            accounts[account.id] = account
            direction = Direction.CREDIT if difference > 0 else Direction.DEBIT
            exchange = ledger.Line(account.id, direction, abs(difference), unit)
            entry = replace(entry, lines=(*entry.lines, exchange))
    return entry


def _said_days(listings: Sequence[Listing], currency: str) -> tuple[date, date] | None:
    """The days of which the printed balances of the files of an account say what it changed by: from the first of them
    to the last, as what lies between two files follows from their balances."""
    days = [(of.printed.start, of.printed.end) for of in listings if of.printed and of.currency == currency]
    return (min(start for start, _ in days), max(end for _, end in days)) if days else None


def said_by_statements(listings: Sequence[Listing], currency: str, first: date, last: date) -> bool:
    """Whether the statements say every one of these days, so that a total that a person noted for them is not used."""
    days = _said_days(listings, currency)
    return days is not None and days[0] <= first and last <= days[1]


def total_entry_id(total_id: UUID) -> UUID:
    """The transaction of what a noted total leaves unexplained."""
    return uuid5(NAMESPACE, f"total {total_id}")


async def said_of_totals(user_id: UUID, totals: Sequence[typed.Total]) -> dict[UUID, tuple[UUID, bool]]:
    """By total: the account that it is of now, and whether it is used: no statement says its months."""
    read, _ = await _read_as_said(user_id)
    async with session() as db:
        by_hand = await typed.load(db, user_id)
    own, of_ledger, files, merged = _own_of(user_id, read, by_hand)
    now = _now(by_hand.known, of_ledger, files, merged)
    found = {}
    for total in totals:
        account_id = now.get(total.account_id, total.account_id)
        listings = own[account_id].listings if account_id in own else ()
        said = said_by_statements(listings, total.currency, total.first_day, total.last_day)
        found[total.id] = account_id, not said
    return found


def _with_totals(
    user_id: UUID,
    base: str,
    totals: Sequence[typed.Total],
    accounts: dict[UUID, ledger.Account],
    entries: Sequence[ledger.Entry],
    printed: Mapping[UUID, Sequence[Listing]],
    now: Mapping[UUID, UUID],
    rates: Mapping,
) -> list[ledger.Entry]:
    """The entries with what the totals that a person noted add: where the statements do not say every day of the
    months, what the records of them, the rows of files too, do not add up to is unexplained, on their last day. Where
    the days that no statement says are only before the first one, it is on the day before that: the printed balance has
    the change already, and the account held that much more or less before the months."""
    found = list(entries)
    for total in totals:
        account_id = now.get(total.account_id, total.account_id)
        account = accounts.get(account_id)
        listings = printed.get(account_id, ())
        if account is None or said_by_statements(listings, total.currency, total.first_day, total.last_day):
            continue
        recorded = ZERO  # as a debit of the account
        for entry in found:
            if any(accounts[line.account_id].nature is Nature.OPENING for line in entry.lines):
                continue
            recorded += sum(
                ledger.sign(line, AccountType.ASSET) * line.amount
                for line in entry.lines
                if (line.account_id, line.currency) == (account_id, total.currency)
                and total.first_day <= (line.day or entry.day) <= total.last_day
            )
        debit = total.change if account.type is AccountType.ASSET else -total.change
        if not (unexplained := debit - recorded):
            continue

        def line(of: UUID, debited: Decimal, on: date) -> ledger.Line:
            way = Direction.DEBIT if debited > 0 else Direction.CREDIT
            rate = None if total.currency == base else pricing.rate_of(rates.get(total.currency), on)
            return ledger.Line(of, way, abs(debited), total.currency, rate)

        def entry_of(entry_id: UUID, day: date, memo: str, side: Side, debited: Decimal, source: UUID) -> ledger.Entry:
            other = _other_account(user_id, base, side, total.currency)
            accounts[other.id] = other
            lines = (line(account_id, debited, day), line(other.id, -debited, day))
            return ledger.Entry(entry_id, day, memo, source, base, lines)

        day = total.last_day
        said = _said_days(listings, total.currency)
        if said and total.first_day < said[0] and total.last_day <= said[1]:  # only days before the statements
            day = min(day, said[0] - ONE_DAY)
            opening_id = uuid5(NAMESPACE, f"{account_id} opening")
            opening = next((of for of in found if of.id == opening_id), None)
            held = ZERO
            if opening:
                found.remove(opening)
                held = sum(
                    ledger.sign(each, AccountType.ASSET) * each.amount
                    for each in opening.lines
                    if each.account_id == account_id
                )
            if before := held - unexplained:
                since = min(opening.day if opening else total.first_day, total.first_day)
                memo, source = (opening.memo, opening.source_id) if opening else ("Opening balance", total.id)
                found.append(entry_of(opening_id, since, memo, Side.OPENING, before, source))
        noted = entry_of(
            total_entry_id(total.id),
            day,
            "A total that you noted, not all of it recorded",
            Side.UNEXPLAINED,
            unexplained,
            total.id,
        )
        # The months that it says, as the days around them that no file covers.
        found.append(replace(noted, gap_from=total.first_day - ONE_DAY, gap_to=total.last_day + ONE_DAY))
    return found


# What a person can have made to stand for a debt: a repayment that names it goes to it.
_LOAN_KINDS = (None, Nature.LOAN.value, Nature.MORTGAGE.value, Nature.OTHER_LIABILITY.value)

Loans = Mapping[tuple[str, str], UUID]  # by the name, folded, and the currency of a debt that a person made


def _loans(known: Sequence[typed.Known], now: Mapping[UUID, UUID]) -> dict[tuple[str, str], UUID]:
    """The debts that a person made, by each name of them: what they were first called, and what they are now."""
    return {
        (name.casefold(), of.currency): now[of.account_id]
        for of in sorted(known, key=lambda of: str(of.account_id))
        if of.made and of.type is AccountType.LIABILITY and of.kind in _LOAN_KINDS
        for name in (of.known_as, of.name)
        if name
    }


def _loan_of(of: UUID | Side | Category | Named, currency: str, loans: Loans) -> UUID | None:
    """The debt of the person's own that the principal of a loan is said to be of."""
    if isinstance(of, Named) and of.category is Category.LOAN_PRINCIPAL:
        return loans.get((of.name.casefold(), currency))
    return None


def _derived(
    user_id: UUID, base: str, accounts: dict[UUID, ledger.Account], entries: Sequence[Entry], loans: Loans
) -> list[ledger.Entry]:
    """The entries as the ledger takes them. `accounts` holds the own ones and takes the others that entries use."""
    own = dict(accounts)

    def line(of: Line) -> ledger.Line:
        if isinstance(of.of, UUID):
            account = own[of.of]
        elif loan := _loan_of(of.of, of.currency, loans):
            account = accounts[loan] = replace(accounts[loan], nature=accounts[loan].nature or Nature.LOAN)
        else:
            account = _other_account(user_id, base, of.of, of.currency)
            accounts[account.id] = account
        return ledger.Line(
            account.id, of.direction, of.amount, of.currency, of.rate, _category(of.of), of.on, of.memo, of.source
        )

    return [
        ledger.Entry(
            entry.id,
            entry.on,
            entry.memo,
            entry.source,
            base,
            tuple(line(of) for of in entry.lines),
            *(entry.gap or (None, None)),
            evidence=entry.evidence,
        )
        for entry in entries
    ]


READ_WRONG = "read wrong"  # how the reason of a row starts where a person typed what it moved in truth


def _reason(event: Event, wrong: bool) -> str:
    if wrong:
        return f"{READ_WRONG}: the entry that a person typed moves what the printed balances of the file show"
    if event.told:
        return "the same payment in two files, as a person said"
    if event.other is not None:
        return "exchange between own accounts" if event.exchanged else "transfer between own accounts"
    files = len({row.file_id for row in event.rows})
    same = "reference number and amount" if len({row.on for row in event.rows}) > 1 else "day and amount"
    return f"the same {same} in {files} files" if files > 1 else ""


def judged_reason(reason: str) -> str | None:
    """Why the model attached a row to a record, where the reason of the row says that it did."""
    return reason.removeprefix(_JUDGED) if reason.startswith(_JUDGED) else None


def _word(of: Said) -> Word:
    return Word(Category(of.value["category"]), of.by_person, of.value["account"], of.reason)


def _row_words(holding: Sequence[Said], read: Read) -> dict[UUID, Word]:
    """What a person said single movements are, by the id of the row that says each now."""
    said = {of.subject: _word(of) for of in holding if of.aspect is Aspect.CATEGORY and of.subject.startswith("row ")}
    return {row_id: said[subject] for row_id, subject in read.subjects.items() if subject in said}


def _said_on(holding: Sequence[Said], read: Read) -> set[tuple[UUID, UUID]]:
    """Which rows a person gave a category or a split on which transaction, by the ids of the row and of it."""
    of_subject: defaultdict[str, set[UUID]] = defaultdict(set)
    for of in holding:
        if of.by_person and of.aspect in (Aspect.CATEGORY, Aspect.SPLIT) and of.transaction_id:
            of_subject[of.subject].add(of.transaction_id)
    return {(row_id, key) for row_id, subject in read.subjects.items() for key in of_subject.get(subject, ())}


def _payer_subject(name: str, money_in: bool, *, by_person: bool) -> str:
    """A person's word on a payer is kept beside the model's: it wins, and taking it back leaves the model's."""
    return f"{'said ' if by_person else ''}{'in' if money_in else 'out'} {name}"


def note_subject(entry_id: UUID) -> str:
    """What a person's word on a note is kept under: what it was for, and what it was put into."""
    return f"note {entry_id}"


def _note_words(holding: Sequence[Said]) -> dict[UUID, dict[Aspect, Any]]:
    """What a person said of notes, by the id of the note."""
    found: defaultdict[UUID, dict[Aspect, Any]] = defaultdict(dict)
    for of in holding:
        if of.subject.startswith("note "):
            found[UUID(of.subject.removeprefix("note "))][of.aspect] = of.value
    return found


def _as_said_of(
    user_id: UUID,
    base: str,
    of: typed.Hand,
    said: Mapping[Aspect, Any],
    what_for: Collection[UUID],  # the accounts of income, spending, loans and investments
    accounts: dict[UUID, ledger.Account],  # takes those that the words name
    now: Mapping[UUID, UUID],
    loans: Loans,
) -> typed.Hand:
    """The note with what a person said since it was typed: the amount or the day that it should have had, the account
    that the money is of, and a category or shares of what it was for. What was typed stays as it is."""
    if moved := said.get(Aspect.ACCOUNT):
        old, new = (now.get(UUID(moved[end]), UUID(moved[end])) for end in ("from", "to"))
        lines = (
            replace(line, account_id=new) if now.get(line.account_id, line.account_id) == old else line
            for line in of.lines
        )
        of = replace(of, lines=tuple(lines))
    if amount := said.get(Aspect.AMOUNT):
        of = replace(of, lines=tuple(replace(line, amount=Decimal(amount)) for line in of.lines))
    if day := said.get(Aspect.DAY):
        of = replace(of, day=date.fromisoformat(day), month_only=False)
    lines = [line for line in of.lines if line.account_id in what_for]
    if not lines or not (said.get(Aspect.CATEGORY) or said.get(Aspect.SPLIT)):
        return of

    def on(part: Mapping[str, Any], way: Direction, currency: str) -> UUID:
        category = Category(part["category"])
        target: Side | Category | Named = category
        if category is Category.CARD_REPAYMENT and way is Direction.DEBIT:
            target = Side.CARD_BILL
        elif category in OWN_MOVE:
            target = Side.OUTSIDE
        elif CATEGORIES[category].type is None:
            target = Side.CONFIRM_EXPENSE if way is Direction.DEBIT else Side.CONFIRM_INCOME
        elif part["account"]:
            target = Named(category, part["account"])
        if loan := _loan_of(target, currency, loans):
            return loan
        account = _other_account(user_id, base, target, currency)
        accounts[account.id] = account
        return account.id

    if not (shares := said.get(Aspect.SPLIT)):
        word = said[Aspect.CATEGORY]
        moved = [
            replace(line, account_id=on(word, line.direction, line.currency)) if line in lines else line
            for line in of.lines
        ]
        return replace(of, lines=tuple(moved))
    currency = lines[0].currency
    split = [line for line in lines if line.currency == currency]
    net = sum((line.amount if line.direction is Direction.DEBIT else -line.amount for line in split), ZERO)
    way, back = (Direction.DEBIT, Direction.CREDIT) if net > 0 else (Direction.CREDIT, Direction.DEBIT)
    rate = split[0].rate
    parts = [typed.HandLine(on(part, way, currency), way, Decimal(part["amount"]), currency, rate) for part in shares]
    if left := abs(net) - sum((part.amount for part in parts), ZERO):
        rest = way if left > 0 else back  # more shares than money go the other way
        confirm = {"category": Category.TO_CONFIRM.value}
        parts.append(typed.HandLine(on(confirm, rest, currency), rest, abs(left), currency, rate))
    return replace(of, lines=(*(line for line in of.lines if line not in split), *parts))


def pair_subject(entry_id: UUID, subject: str) -> str:
    """What a person's word on whether a note is a line is kept under."""
    return f"pair {entry_id} {subject}"


def _pair_words(holding: Sequence[Said], read: Read) -> dict[tuple[UUID, UUID], bool]:
    """What a person said of whether a note is a line, by the id of the note and of each row that says the line now,
    the latest said first."""
    of_subject: defaultdict[str, list[UUID]] = defaultdict(list)
    for row_id, subject in read.subjects.items():
        of_subject[subject].append(row_id)
    found = {}
    for of in sorted(holding, key=lambda of: of.number, reverse=True):
        if of.aspect is Aspect.PAIR and of.subject.startswith("pair "):
            _, entry_id, subject = of.subject.split(" ", 2)
            found.update({(UUID(entry_id), row_id): of.value for row_id in of_subject.get(subject, ())})
    return found


def _payer_words(holding: Sequence[Said]) -> dict[tuple[str, bool], Word]:
    said = {}
    for of in sorted(holding, key=lambda of: of.by_person):  # a person's last, so that it wins
        kind, _, name = of.subject.removeprefix("said ").partition(" ")
        if of.aspect is Aspect.CATEGORY and kind != "row":
            said[(name, kind == "in")] = _word(of)
    return said


@dataclass(frozen=True)
class Books:
    own: dict[UUID, OwnAccount]  # by the id of the account that each of them is
    events: list[Event]
    accounts: list[ledger.Account]
    entries: list[ledger.Entry]
    stood_for: dict[UUID, UUID]  # the events that a typed entry stands for
    read_wrong: frozenset[UUID]  # those of them whose rows were read with another amount than the person typed
    held: list[Held]  # the notes and receipts that are not counted until a person answers
    joined: dict[UUID, UUID]  # by the id of an entry that a person put into another transaction: the id of that one
    judged: dict[UUID, str]  # by a row that the model attached to a record: why
    omitted: list[Omitted] = field(default_factory=list)  # the balances that a later statement leaves out


def _joined(
    events: Sequence[Event],
    subjects: Mapping[UUID, str],
    stood_for: Mapping[UUID, UUID],
    notes: Sequence[UUID],  # those that do not wait
    noted: Mapping[UUID, str],  # by a note: what the movement that a person put it into is kept under
) -> dict[UUID, UUID]:
    """Which entries are part of which other one, by what a person put together."""
    entry_of = {note_subject(key): key for key in notes}
    into_of: dict[UUID, str] = {key: target for key, target in noted.items() if key in entry_of.values()}
    for event in events:
        entry = _entry_of(event, stood_for)
        entry_of |= {subjects[row.id]: entry for row in event.rows if row.id in subjects}
        if event.joins and event.id not in stood_for:  # of a row that a note stands for, the note says it
            into_of.setdefault(entry, event.joins)
    found = {}
    for entry in into_of:
        into, seen = entry, {entry}
        while (above := entry_of.get(into_of.get(into, ""))) is not None and above not in seen:
            into = above
            seen.add(into)
        if into != entry:
            found[entry] = into
    return found


def _put_together(entries: Sequence[ledger.Entry], joined: Mapping[UUID, UUID]) -> list[ledger.Entry]:
    """The entries with those that a person put into another one as lines of that one, each on its own day and with its
    own words. Every line of each stays, so no report's figure changes."""
    ids = {entry.id for entry in entries}
    into: defaultdict[UUID, list[ledger.Entry]] = defaultdict(list)
    for entry in entries:
        if joined.get(entry.id) in ids:
            into[joined[entry.id]].append(entry)
    found = []
    for entry in entries:
        if joined.get(entry.id) in ids:
            continue
        others = sorted(into.get(entry.id, ()), key=lambda of: (of.day, str(of.id)))
        lines = [
            replace(line, day=line.day or of.day, memo=line.memo or of.memo, source_id=line.source_id or of.source_id)
            for of in others
            for line in of.lines
        ]
        evidence = [one for of in others for one in of.evidence]
        found.append(replace(entry, lines=(*entry.lines, *lines), evidence=(*entry.evidence, *evidence)))
    return found


def _drop_listed_receipts(own: dict[UUID, OwnAccount], events: Sequence[Event]) -> None:
    """`Receipts` holds what no statement lists, and is not there when nothing is left in it. A receipt that stands for
    a listed movement is a row of its event, and no file of an account beside which a person could put another."""
    kept = {
        (row.reading_account_id, row.currency) for event in events for row in event.rows if own[row.account_id].receipts
    }
    for key, account in list(own.items()):
        if account.receipts:
            account.listings = [of for of in account.listings if (of.reading_account_id, of.currency) in kept]
            if not account.listings:
                del own[key]


def _told_of(listings: Sequence[Listing], made: Mapping[UUID, typed.Known]) -> list[Listing]:
    """What a person said of a file, that it is of an account which they made, holds while that account is there, in
    the currency of the file. The file is then a card's or not as that account is."""
    told = []
    for listing in listings:
        if listing.said_account:
            account = made.get(listing.said_account)
            if account is None or account.currency != listing.currency:
                listing = replace(listing, said_account=None)
            else:
                listing = replace(listing, card=account.type is AccountType.LIABILITY)
        told.append(listing)
    return told


def _own_of(
    user_id: UUID, read: Read, by_hand: typed.Typed
) -> tuple[dict[UUID, OwnAccount], dict[UUID, ledger.Account], dict[tuple[UUID, str], list[UUID]], dict[UUID, UUID]]:
    """The own accounts that the files are of, by the id of each: as sorted, as the ledger takes them, which of them
    each file is of, by currency, and which of them a person merged into which."""
    made = {of.account_id: of for of in by_hand.known if of.made}

    def filed(listing: Listing) -> str | None:
        return read.filed.get((str(listing.file_id), listing.currency, name_key(listing.name)))

    own = {
        account.said or _ledger_id(user_id, account.key): account
        for account in own_accounts(_told_of(read.listings, made), filed)
    }
    balances_of = Counter(account.holder for account in own.values())
    merged = _merged(own, read.merged)
    for old, into in merged.items():
        account = own.pop(old)
        own[into].listings.extend(account.listings)
        own[into].basis.update(account.basis)
        if account.holder != own[into].holder:  # else the number is the same, and the name shows it
            own[into].also.extend([*filter(None, [account.number]), *account.also])
    of_ledger: dict[UUID, ledger.Account] = {}
    files: defaultdict[tuple[UUID, str], list[UUID]] = defaultdict(list)
    for key, account in own.items():
        kind, nature = (AccountType.LIABILITY, Nature.CARD) if account.card else (AccountType.ASSET, Nature.BANK)
        if account.securities_only:
            nature = Nature.INVESTMENT  # no file shows money on it
        name = _name(account, balances_of[account.holder] > 1)
        of_ledger[key] = ledger.Account(key, kind, nature, name, account.currency, account.confirmed)
        for listing in account.listings:
            files[(listing.file_id, listing.currency)].append(key)
    return own, of_ledger, files, merged


def _merged(own: Mapping[UUID, OwnAccount], said: Mapping[UUID, UUID]) -> dict[UUID, UUID]:
    """Of what a person merged, what holds: both accounts are there, in one currency, and of one kind. One merged into
    an account that was merged in turn goes to the last of them."""
    found = {}
    for old, into in said.items():
        seen = {old}
        while into in said and into not in seen:
            seen.add(into)
            into = said[into]
        if old in own and into in own and old != into and into not in seen:
            if (own[old].currency, own[old].card) == (own[into].currency, own[into].card):
                found[old] = into
    return found


def _now(
    known: Sequence[typed.Known],
    of_ledger: Mapping[UUID, ledger.Account],
    files: Mapping[tuple[UUID, str], Sequence[UUID]],
    merged: Mapping[UUID, UUID],
) -> dict[UUID, UUID]:
    """Where each account that a person spoke of, or that they merged, is now."""
    spoken = {old: merged.get(now, now) for old, now in locate(known, of_ledger, files).items()}
    return {**merged, **spoken}


def books_of(
    user_id: UUID,
    base: str,
    read: Read,
    words: Mapping[tuple[str, bool], Word],
    said: Mapping[UUID, Word],
    rates: Mapping[str, Mapping[date, Decimal]],
    by_hand: typed.Typed = typed.Typed(),
    pairs: Mapping[tuple[UUID, UUID], bool] = {},  # by a typed entry and a row: a person said it is that line, or not
    said_on: Collection[tuple[UUID, UUID]] = (),  # by a row and a transaction: what it is was said on the latter
    of_notes: Mapping[UUID, Mapping[Aspect, Any]] = {},  # by a typed entry: what a person said of it since
    judged: Mapping[tuple[str, str], str] = {},  # by a record and a row: the model is sure that they are one, and why
    same: Mapping[frozenset[str], bool] = {},  # by two rows: a person said they are one payment, or two
) -> Books:
    """The books that follow from all rows, what the payers are, what a person said of single rows, and what a person
    typed."""
    own, of_ledger, files, merged = _own_of(user_id, read, by_hand)
    of_listing = {
        (listing.reading_account_id, listing.currency): key
        for key, account in own.items()
        for listing in account.listings
    }
    # A cash account that a person said money went to: where it is now, and none when it is gone.
    where = _now(by_hand.known, of_ledger, files, merged)
    cash = {of.account_id: of for of in by_hand.known}
    rows = [
        replace(
            row,
            account_id=of_listing[(row.reading_account_id, row.currency)],
            cash=where[row.cash] if row.cash in cash else None,
        )
        for row in read.rows
    ]

    of_receipt = {of.reading_account_id for of in read.listings if of.receipt}
    periods = {of.reading_account_id: (of.printed.start, of.printed.end) for of in read.listings if of.printed}
    events = events_of(
        rows,
        {
            row.id: None if own[row.account_id].receipts else row.account_id  # `Receipts` is no account that paid
            for row in rows
            if row.reading_account_id in of_receipt
        },
        periods,
    )
    events, paired = one_payment(events, read.subjects, of_receipt, periods, judged, same)
    events, attached = _with_judged_receipts(events, of_receipt, read.subjects, judged)
    _drop_listed_receipts(own, events)
    of_ledger = {key: account for key, account in of_ledger.items() if key in own}  # `Receipts` can be gone
    files = {of_file: [key for key in keys if key in own] for of_file, keys in files.items()}
    now = _now(by_hand.known, of_ledger, files, merged)
    said_accounts: dict[UUID, ledger.Account] = {}
    what_for = {
        of.account_id
        for of in by_hand.known
        if of.type in (AccountType.INCOME, AccountType.EXPENSE) or of.category is not None
    }
    loans = _loans(by_hand.known, now)
    entries_of_notes = [
        _as_said_of(user_id, base, of, of_notes.get(of.id, {}), what_for, said_accounts, now, loans)
        for of in by_hand.entries
    ]
    by_hand = replace(by_hand, entries=entries_of_notes)
    moves = []
    for of in by_hand.entries:
        on = {now.get(line.account_id, line.account_id) for line in of.lines}
        for place, line in enumerate(of.lines):
            account_id = now.get(line.account_id, line.account_id)
            opening = opening_account(user_id, base, line.currency).id in on
            money_in = line.direction is Direction.DEBIT
            moves.append(
                TypedMove(
                    of.id, of.day, account_id, money_in, line.amount, line.currency, opening, place, of.month_only
                )
            )
    judge(events, words, said)
    # Money that names a broker without rows went to its account. A name that an account with money shares says
    # not which of the two is meant.
    with_money = {
        bank_of(account.institution) for key, account in own.items() if of_ledger[key].nature != Nature.INVESTMENT
    }
    brokers = [
        Broker(bank_of(account.institution), account.currency, key)
        for key, account in own.items()
        if of_ledger[key].nature == Nature.INVESTMENT and bank_of(account.institution) not in with_money | {""}
    ]
    book = Book(base, lambda currency, on: pricing.rate_of(rates.get(currency), on), brokers)
    printed = {key: account.listings for key, account in own.items()}
    types = {now[of.account_id]: of.type for of in by_hand.known}
    types |= {key: of.type for key, of in (*of_ledger.items(), *said_accounts.items())}
    stands = _what_notes_say(
        by_hand, now, events, moves, printed, pairs, of_receipt, own, types, book, read.subjects, judged
    )
    attached |= paired | stands.judged
    accounts = dict(of_ledger) | said_accounts
    for row in rows:
        if row.cash and row.cash not in accounts:
            accounts[row.cash] = _spoken_of(next(of for key, of in cash.items() if where[key] == row.cash), row.cash)
    apart = [move for move in moves if (move.entry_id, move.line) not in stands.not_counted]
    of_event = {event_id: entry_id for event_id, (entry_id, _) in {**stands.lines, **stands.backing}.items()}
    gone = omitted({key: (account.holder, account.listings) for key, account in own.items()}, read.answers)
    printed, left = closed_out(gone, events, printed, of_event.keys())
    of_closing = {event.id for event in left}
    waiting = {of.note.entry_id for of in stands.held}
    # What gets no line: a receipt that waits by itself, and a receipt of a note that waits.
    held_events = {event.id for event in events if event.id in waiting}
    held_events |= {event_id for event_id, (entry_id, _) in stands.backing.items() if entry_id in waiting}
    booked = book.entries([*events, *left], printed, of_event, apart, stands.amounts, held_events, stands.spent)
    # The movement that a closed balance left by is no row of a file, and no evidence of anything.
    booked = [
        replace(entry, evidence=tuple(of for of in entry.evidence if of.row_id not in of_closing)) for entry in booked
    ]
    for of in by_hand.known:
        if now[of.account_id] in loans.values():  # there before a line is booked on it
            accounts.setdefault(now[of.account_id], _spoken_of(of, now[of.account_id]))
    entries = _derived(user_id, base, accounts, booked, loans)
    for of in by_hand.known:
        # One that a person made or typed on stays, also when no file gives rise to it.
        if of.made or of.account_id in by_hand.used:
            accounts.setdefault(now[of.account_id], _spoken_of(of, now[of.account_id]))
    by_id = {event.id: event for event in events}
    for of in by_hand.entries:
        matched, receipts = (
            [(by_id[key], place) for key, (entry_id, place) in found.items() if entry_id == of.id]
            for found in (stands.lines, stands.backing)
        )
        rests_on = [event for event, _ in matched + receipts]
        spent = {place: found for (entry_id, place), found in stands.spent.items() if entry_id == of.id}
        withdrawals = {event.id: event for _, events_of_it in spent.values() for event in events_of_it}
        if of.id in waiting:  # it is kept, and in no report until a person answers
            entry = ledger.Entry(of.id, of.day, of.memo, of.id, base, (), typed=True)
        else:
            said = any((row.id, of.id) in said_on for event, _ in matched for row in event.rows)
            entry = _noted(
                user_id, base, of, matched, receipts, spent, said, stands.amounts, rates, accounts, now, book, loans
            )
        evidence = evidence_of(rests_on, counted=False) + cash_of(withdrawals.values())
        entries.append(replace(entry, evidence=evidence))
    entries = _with_totals(user_id, base, by_hand.totals, accounts, entries, printed, now, rates)
    noted = {key: said[Aspect.MERGE] for key, said in of_notes.items() if Aspect.MERGE in said}
    notes = [of.id for of in by_hand.entries if of.id not in waiting]
    joined = _joined(events, read.subjects, of_event, notes, noted)
    return Books(
        own,
        events,
        _as_said(accounts, by_hand.known, now),
        _put_together(entries, joined),
        of_event,
        frozenset(stands.amounts),
        stands.held,
        joined,
        {row.id: attached[event.id] for event in events if event.id in attached for row in event.rows},
        gone,
    )


@dataclass(frozen=True)
class _Notes:
    """What the notes and the receipts turn out to be beside the lines of the statements."""

    lines: dict[UUID, tuple[UUID, int]]  # by the event of a line: the note that says it, and the line of the note
    backing: dict[UUID, tuple[UUID, int]]  # by the event of a receipt: the note of the same payment, and its line
    amounts: dict[UUID, Decimal]  # by the event of a line that was read wrong: what it moved in truth
    spent: dict[tuple[UUID, int], tuple[Decimal, list[Event]]]  # by note and line: how much is cash taken out, of what
    held: list[Held]  # those that are not counted until a person answers
    not_counted: set[tuple[UUID, int]]  # by note and line: what moves no money of its own
    judged: dict[UUID, str]  # by the event of a line that the model attached a note to: why


def _note_key(entry_id: UUID, line: int) -> str:
    """What the model's answer about a line of a note is kept under."""
    return f"note {entry_id} {line}"


def _receipt_key(event: Event, subjects: Mapping[UUID, str]) -> str:
    """What the model's answer about a receipt is kept under: what its row says, whatever id its event has."""
    return f"receipt {subjects[event.first.id]}"


def _sure_of(
    record: str, events: Sequence[Event], subjects: Mapping[UUID, str], judged: Mapping[tuple[str, str], str]
) -> tuple[Event, str] | None:
    """The line that the model is sure a record is, of these lines, and why."""
    return next(
        (
            (event, judged[record, subjects[row.id]])
            for event in events
            for row in event.rows
            if (record, subjects[row.id]) in judged
        ),
        None,
    )


def _with_judged_receipts(
    events: list[Event],
    of_receipt: set[UUID],
    subjects: Mapping[UUID, str],
    judged: Mapping[tuple[str, str], str],
) -> tuple[list[Event], dict[UUID, str]]:
    """The events with each receipt that the model is sure is a line of a statement put into that line: one movement
    then, with the amount and the day of the statement. One that a person made its own movement stays one. With them,
    why, by the event of the line."""

    def lines_alone(event: Event) -> bool:
        return all(row.reading_account_id not in of_receipt for row in event.rows)

    found = {event.id: event for event in events}
    why: dict[UUID, str] = {}
    for receipt in events:
        if any(row.reading_account_id not in of_receipt or row.alone for row in receipt.rows) or receipt.void:
            continue
        way = receipt.first.currency, receipt.first.money_in
        lines = [
            event
            for event in found.values()
            if lines_alone(event) and not event.void and (event.first.currency, event.first.money_in) == way
        ]
        if sure := _sure_of(_receipt_key(receipt, subjects), lines, subjects, judged):
            line, why[sure[0].id] = sure
            paid = [replace(row, account_id=line.first.account_id) for row in receipt.rows]
            found[line.id] = replace(line, rows=[*line.rows, *paid])
            del found[receipt.id]
    return list(found.values()), why


def _what_notes_say(
    by_hand: typed.Typed,
    now: Mapping[UUID, UUID],
    events: list[Event],
    moves: Sequence[TypedMove],
    printed: Mapping[UUID, Sequence[Listing]],
    pairs: Mapping[tuple[UUID, UUID], bool],
    of_receipt: set[UUID],
    own: Mapping[UUID, OwnAccount],
    types: Mapping[UUID, AccountType],
    book: Book,
    subjects: Mapping[UUID, str],
    judged: Mapping[tuple[str, str], str],  # by record and row: the model is sure of it
) -> _Notes:
    """A line of a statement decides how much money moved; a note and a receipt say what for. So, of the notes that a
    person typed: which lines they are, which receipts are of them, which of the others is cash that was taken out
    before, and which wait to be answered. A receipt of no note that no line stands for is as a note."""

    def refused(note: TypedMove, event: Event) -> bool:
        return any(pairs.get((note.entry_id, row.id)) is False for row in event.rows)

    statements = [event for event in events if any(row.reading_account_id not in of_receipt for row in event.rows)]
    listed = {event.id for event in statements}
    # One that no statement lists, of an account that paid it.
    receipts = [
        event
        for event in events
        if event.id not in listed and not event.void and not own[event.first.account_id].receipts
    ]
    # An opening balance is what was there, not money that moved: no row of a file is it.
    of_money = [of for of in moves if not of.opening]
    by_row = {row.id: event for event in statements for row in event.rows}
    # The accounts that money is on, where a line can be: those of files, and those of money that a person made.
    money = set(own) | {
        now[of.account_id]
        for of in by_hand.known
        if of.made
        and of.type in (AccountType.ASSET, AccountType.LIABILITY)
        and {of.kind, of.nature} <= {None, Nature.BANK.value, Nature.CARD.value}
    }
    chosen: list[tuple[Event, TypedMove]] = []  # what a person said is this line, however far apart
    for (entry_id, row_id), same in pairs.items():  # the latest said first: it wins over an earlier one
        event = by_row.get(row_id) if same else None
        if event is None or event.void or any(event.id == of.id for of, _ in chosen):
            continue
        way = (event.first.currency, event.first.money_in)
        said = {id(of) for _, of in chosen}
        # That of the account of the line first: a note typed on another account means this line all the same.
        for of in sorted(of_money, key=lambda of: of.account_id != event.first.account_id):
            if of.entry_id == entry_id and id(of) not in said and (of.currency, of.money_in) == way:
                if of.account_id in money or of.account_id == event.first.account_id:
                    chosen.append((event, of))
                    break
    used = {id(of) for _, of in chosen}
    taken = {event.id for event, _ in chosen}
    free = [of for of in statements if of.id not in taken]
    several = of_several(free, [of for of in of_money if id(of) not in used], refused)
    used |= {id(of.note) for of in several}
    typed_rows = chosen + stood_for(free, [of for of in of_money if id(of) not in used], refused)
    used |= {id(of) for _, of in typed_rows}
    unused = [of for of in of_money if id(of) not in used]
    wrong = read_wrong(statements, unused, printed, {event.id for event, _ in typed_rows}, refused)
    used |= {id(of) for _, of in wrong}
    amounts = {event.id: signed(of) for event, of in wrong}
    lines = {event.id: (of.entry_id, of.line) for event, of in typed_rows + wrong}
    backing = {event.id: (of.entry_id, of.line) for event, of in stood_for(receipts, of_money, refused)}

    alone = [event for event in receipts if event.id not in backing]
    as_notes = [move_of(event) for event in alone]
    unused = [of for of in of_money if id(of) not in used]
    own_payment = {event.id for event in alone if event.alone}
    waiting = held([*unused, *as_notes], statements, printed, refused, amounts, lines, own_payment)
    of_receipts = {event.id for event in alone}
    waiting = [replace(of, receipt=of.note.entry_id in of_receipts) for of in waiting]
    matched = {of.entry_id for _, of in typed_rows + wrong}
    other_lines = [event for event in statements if event.id not in lines]
    waiting = or_elsewhere(
        several + waiting, [of for of in unused if of.entry_id not in matched], money, other_lines, refused
    )
    # A receipt of no known account waits until a person names one, or cash.
    waiting += [
        Held(move_of(event), "account", None, receipt=True)
        for event in events
        if not event.void and own[event.first.account_id].receipts
    ]

    # Of what the rules leave to be answered, the model answered what it is sure of.
    attached: dict[UUID, str] = {}
    for of in [of for of in waiting if not of.receipt]:
        note = of.note
        free = [
            event
            for event in statements
            if event.id not in lines
            and not event.void
            and (event.first.currency, event.first.money_in) == (note.currency, note.money_in)
            and not refused(note, event)
        ]
        if sure := _sure_of(_note_key(note.entry_id, note.line), free, subjects, judged):
            event, attached[sure[0].id] = sure
            lines[event.id] = note.entry_id, note.line
            waiting.remove(of)

    # A note that waits counts nothing: the lines that it would have been are booked by themselves.
    notes = {of.note.entry_id for of in waiting}
    lines = {key: found for key, found in lines.items() if found[0] not in notes}
    amounts = {key: amount for key, amount in amounts.items() if key in lines}
    set_aside = set(lines) | set(backing) | notes
    others = [event for event in events if event.id not in set_aside]
    pair_transfers(others, book.value)

    # Cash: an account that a person made, of which there is no file and into which they put nothing. What they note it
    # paid, after cash was taken out of a bank, is that cash, and is not spent twice.
    filled = {of.account_id for of in moves if of.money_in}
    filled |= {event.first.cash for event in events if event.first.cash}
    cash = (
        {
            now[of.account_id]
            for of in by_hand.known
            if of.made and of.type is AccountType.ASSET and {of.kind, of.nature} <= {None, Nature.BANK.value}
        }
        - {key for key, account in own.items() if not all(of.receipt for of in account.listings)}
        - filled
    )
    spending = {
        of.id
        for of in by_hand.entries
        if all(
            types.get(now.get(line.account_id, line.account_id)) is AccountType.EXPENSE
            for line in of.lines
            if line.direction is Direction.DEBIT
        )
    }
    cash_notes = [
        of
        for of in of_money
        if id(of) not in used
        and of.entry_id not in notes
        and of.account_id in cash
        and not of.money_in
        and of.entry_id in spending
    ]
    paid_in_cash = [  # a receipt of cash spending is as such a note
        move_of(event)
        for event in alone
        if event.first.account_id in cash
        and not (event.first.money_in or event.alone)
        and (event.category is Category.TO_CONFIRM or CATEGORIES[event.category].type is AccountType.EXPENSE)
    ]
    # Money that went to a cash account is spent from that account, not out of the withdrawal.
    spent = from_withdrawals(cash_notes + paid_in_cash, [event for event in others if not event.first.cash], refused)

    stood = set(lines.values()) | set(backing.values())
    not_counted = stood | {(of.entry_id, of.line) for of in moves if of.entry_id in notes}
    return _Notes(lines, backing, amounts, spent, waiting, not_counted, attached)


def _noted(
    user_id: UUID,
    base: str,
    of: typed.Hand,
    matched: Sequence[tuple[Event, int]],  # the lines of statements that the note says, each with its place in the note
    receipts: Sequence[tuple[Event, int]],  # the receipts of it
    spent: Mapping[int, tuple[Decimal, list[Event]]],  # by place: what is of cash taken out, the latest first
    said_here: bool,  # a person gave the line a category or a split on the transaction of the note
    read_wrong_amounts: Mapping[UUID, Decimal],
    rates: Mapping[str, Mapping[date, Decimal]],
    accounts: dict[UUID, ledger.Account],
    now: Mapping[UUID, UUID],
    book: Book,
    loans: Loans,
) -> ledger.Entry:
    """The entry of a note. Where it says lines of statements, the amounts and the days are theirs, and what the person
    typed says what the money was for, unless they said something else of the line since."""

    def put_right(event: Event) -> Event:
        """The event with what it moved in truth, where it was read wrong."""
        if event.id not in read_wrong_amounts:
            return event
        true = abs(read_wrong_amounts[event.id])
        return replace(event, rows=[replace(row, amount=true) for row in event.rows])

    if len(matched) == 1 and said_here:
        of_line = book.of_line(put_right(matched[0][0]))
        (entry,) = _derived(user_id, base, accounts, [replace(of_line, id=of.id, memo=of.memo)], loans)
        return replace(entry, typed=True)

    by_way = sorted((put_right(event) for event, _ in matched), key=lambda event: event.first.money_in)
    if len(of.lines) == 2 and [event.first.money_in for event in by_way] == [False, True]:
        out, into = by_way
        if out.first.account_id != into.first.account_id:  # two own accounts: each side on its own day
            (entry,) = _derived(
                user_id, base, accounts, [replace(book.between(out, into), id=of.id, memo=of.memo)], loans
            )
            return replace(entry, typed=True)

    lines = list(of.lines)
    for event, place in matched:  # where the line is of another account than the note was typed on, the line's holds
        lines[place] = replace(lines[place], account_id=event.first.account_id)
    # Read wrong: the person typed it right, and keeps what they typed.
    said = {place: event.first.amount for event, place in matched if event.id not in read_wrong_amounts}
    for place, amount in said.items():
        lines[place] = replace(lines[place], amount=amount)
    if len(lines) == 2 and len(said) == 1:  # the other side of the same money
        ((place, amount),) = said.items()
        other = lines[1 - place]
        if (other.currency, of.lines[1 - place].amount) == (lines[place].currency, of.lines[place].amount):
            lines[1 - place] = replace(other, amount=amount)

    def confirm(money_in: bool, currency: str) -> UUID:
        side = Side.CONFIRM_INCOME if money_in else Side.CONFIRM_EXPENSE
        account = _other_account(user_id, base, side, currency)
        accounts.setdefault(account.id, account)
        return account.id

    def over(entries: Sequence[typed.HandLine], currency: str) -> Decimal:
        of_it = (line for line in entries if line.currency == currency)
        return sum((line.amount if line.direction is Direction.DEBIT else -line.amount for line in of_it), Decimal(0))

    ways = {lines[place].direction for place in said}
    for currency in sorted({line.currency for line in of.lines}):
        # A split that no longer adds up: what differs is to confirm. An exchange never did: rates say what it leaves.
        if over(of.lines, currency) or not (more := over(lines, currency)):
            continue
        money_in = ways == {Direction.DEBIT} if len(ways) == 1 else more > 0
        way = Direction.CREDIT if more > 0 else Direction.DEBIT
        lines.append(typed.HandLine(confirm(money_in, currency), way, abs(more), currency))
    for place, (part, _) in spent.items():
        line = lines[place]
        lines.append(typed.HandLine(confirm(False, line.currency), line.direction, part, line.currency, line.rate))
        lines[place] = replace(line, amount=line.amount - part)

    # The day is a statement's, else a receipt's, else that of the cash that all of it is of, else the typed one.
    days = [event.first.on for event, _ in sorted(matched, key=lambda each: each[0].first.money_in)]
    days += [event.first.on for event, _ in receipts]
    days += [of_these[0].first.on for place, (part, of_these) in spent.items() if part == of.lines[place].amount]
    day = days[0] if days else of.day
    noted = replace(of, day=day, lines=tuple(line for line in lines if line.amount))
    return typed_entry(user_id, base, noted, rates, accounts, now)


def _other_way(direction: Direction) -> Direction:
    return Direction.CREDIT if direction is Direction.DEBIT else Direction.DEBIT


def file_accounts_of(user_id: UUID, books: Books) -> list[dict]:
    """Which own account each account of each file is, and which account that is for what it holds."""
    return [
        {
            "file_id": listing.file_id,
            "reading_account_id": listing.reading_account_id,
            "account_id": key,
            "holder_id": _ledger_id(user_id, f"holder {account.holder}"),
            "currency": listing.currency,
            "how": "unsure"
            if listing.file_id in account.guessed
            else account.basis.get((listing.reading_account_id, listing.currency), account.how),
            "name": listing.name,
        }
        for key, account in books.own.items()
        for listing in account.listings
    ]


def holders_of(file_accounts: Sequence[FileAccountRow], accounts: Sequence[ledger.Account]) -> dict[UUID, Holder]:
    """The own account of each account of a file as one that holds securities, by the id of the latter."""
    of_holder: defaultdict[UUID, dict[str, UUID]] = defaultdict(dict)
    for row in sorted(file_accounts, key=lambda row: row.currency):
        of_holder[row.holder_id][row.currency] = row.account_id
    by_id = {account.id: account for account in accounts}
    named = {key: [by_id[of] for of in ids.values() if of in by_id] for key, ids in of_holder.items()}
    holders = {
        key: Holder(key, own[0].name, all(of.confirmed for of in own), of_holder[key])
        for key, own in named.items()
        if own
    }
    return {row.reading_account_id: holders[row.holder_id] for row in file_accounts if row.holder_id in holders}


async def _fetch_rates(
    user_id: UUID, *on: date, also: Mapping[str, set[date]] | None = None, view: str | None = None
) -> bool:
    """Ask for the rates that the rows, the printed balances, the days ``on`` and the days of ``also`` by currency lack,
    and for those of ``view``, a currency that a report is read in, on all of these days. True: one was stored."""
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
    days: defaultdict[str, set[date]] = defaultdict(set)
    async with session() as db:
        for price in await pricing.stored_prices(db, user_id):
            days[price.currency].add(price.day)
        for of in await typed.hands(db, user_id):
            for line in of.lines:
                days[line.currency].add(of.day)
        for of in await pricing.stated_valuations(db, user_id):
            days[of.currency].add(of.day)
    taken = {}  # by account of a reading: the currency of what its file names none for
    for header in await extraction.headers(user_id):
        taken[header.account_id] = header.taken_currency
        for balance in header.balances:
            if balance.on:
                days[balance.currency or header.taken_currency].add(balance.on)
        if header.listed:
            for holding in header.listed.holdings:
                day = header.listed.on or header.uploaded_at.date()
                days[holding.currency or header.taken_currency].add(day)
    for row in await extraction.rows(user_id, limit=None, offset=0):
        if row.date and row.account_id in taken:
            days[row.currency or taken[row.account_id]].add(row.date)
    for currency, asked in (also or {}).items():
        days[currency] |= asked
    if view and view != base:
        days[view].update(on, *days.values())
    for of_currency in days.values():
        # No rate is after today, and none is needed before the first day of the currency.
        first = min(of_currency)
        of_currency.update(max(min(day, date.today()), first) for day in on)
    return await pricing.fetch_missing(user_id, base, days)


async def refresh_rates(
    user_id: UUID, *on: date, also: Mapping[str, set[date]] | None = None, view: str | None = None
) -> None:
    """Before a report of the days ``on``: fetch what is lacking, and book anew when that brought a rate."""
    if await _fetch_rates(user_id, *on, also=also, view=view):
        await rebuild(user_id, "rates")


def _can_be(read: Read, holding: Sequence[Said], books: Books) -> list[tuple[Held, list[Event]]]:
    """Each record that waits, with the lines that it can be, the nearest first: of its currency and way, not stood for
    by another record, and not one that a person has said it is not."""
    of_receipt = {of.reading_account_id for of in read.listings if of.receipt}
    pairs = _pair_words(holding, read)
    events = {event.id for event in books.events}
    lines = [event for event in books.events if any(row.reading_account_id not in of_receipt for row in event.rows)]
    receipted = {
        event.id for event in lines if any(row.reading_account_id in of_receipt for row in event.rows)
    }  # it has one

    def refused(note: TypedMove, event: Event) -> bool:
        return any(pairs.get((note.entry_id, row.id)) is False for row in event.rows)

    found = []
    for of in books.held:
        taken = receipted if of.receipt and of.note.entry_id in events else books.stood_for
        found.append((of, may_be(of.note, [event for event in lines if event.id not in taken], refused)))
    return found


def _to_judge(read: Read, holding: Sequence[Said], books: Books, memos: Mapping[UUID, str]) -> list[matches.Asked]:
    """The records that wait, each with the lines that it can be, of those that the model was not asked about."""
    asked, _ = matches.judged(holding)
    names = {account.id: account.name for account in books.accounts}
    events = {event.id: event for event in books.events}

    def said(account_id: UUID, on: date, amount: Decimal, currency: str, money_in: bool, text: str) -> dict[str, str]:
        return {
            "day": on.isoformat(),
            "money": "in" if money_in else "out",
            "amount": f"{amount.normalize():f}",
            "currency": currency,
            "text": llm.clean_user_text(text, 200),
            "account": llm.clean_user_text(names.get(account_id, "")),
        }

    records = []
    for of, can_be in _can_be(read, holding, books):
        note = of.note
        if of.receipt and note.entry_id in events:
            key, kind = _receipt_key(events[note.entry_id], read.subjects), "a receipt"
            text = events[note.entry_id].first.text
        else:
            key, kind, text = _note_key(note.entry_id, note.line), "typed by hand", memos.get(note.entry_id, "")
        found = can_be[: matches.LINES]
        shown = [
            (
                read.subjects[of_line.id],
                said(of_line.account_id, of_line.on, of_line.amount, of_line.currency, of_line.money_in, of_line.text),
            )
            for of_line in (event.first for event in found)
        ]
        if any((key, line) not in asked for line, _ in shown):
            what = said(note.account_id, note.on, note.amount, note.currency, note.money_in, text)
            records.append(matches.Asked(key, {"kind": kind} | what, shown))
    return records


async def judge_matches(user_id: UUID) -> None:
    """Have the model judge the notes and receipts that the rules leave to be answered, and work the books out again
    where it is sure of one. The call holds no transaction."""
    async with session() as db:
        if not (await users.settings_of(db, user_id)).ai_classification:
            return
        read, holding, books = await _worked_out(db, user_id)
        memos = {of.id: of.memo for of in await typed.hands(db, user_id)}
    records, pairs = _to_judge(read, holding, books, memos), twins.to_ask(read, holding, books.events, books.accounts)
    if not (records or pairs):
        return
    answers = {**await matches.ask(records), **await matches.ask(pairs, twins.QUESTION)}
    await matches.keep(user_id, [*records, *pairs], answers)
    if any(line for line, _ in answers.values()):
        await rebuild(user_id, "matched")


async def rebuild(user_id: UUID, cause: str) -> None:
    """Make the accounts and transactions of the user follow from all rows of all files. Calls no model. `cause`: what
    brought this about, as the history of a transaction that changes says it."""
    await _fetch_rates(user_id)  # before the transaction: the provider can take its time
    async with session() as db:
        # Many files of one upload finish at once: one rebuild of a user at a time, and each reads what is there then.
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"book:{user_id}", 0))))
        read, holding, books = await _worked_out(db, user_id)
        of_payers = _payer_words(holding)
        ids = await ledger.record(db, user_id, books.accounts, books.entries, cause=cause)
        await db.execute(delete(ResolutionRow).where(ResolutionRow.user_id == user_id))
        await db.execute(delete(FileAccountRow).where(FileAccountRow.user_id == user_id))
        if books.events:
            await db.execute(
                insert(ResolutionRow),
                [
                    {
                        "row_id": row.id,
                        "user_id": user_id,
                        "account_id": row.account_id,
                        "event_id": event.id,
                        "other_event_id": event.other.id if event.other else None,
                        "reason": _JUDGED + books.judged[row.id]
                        if row.id in books.judged
                        else _reason(event, event.id in books.read_wrong),
                        "typed_id": books.stood_for.get(event.id),
                        "transaction_id": ids[_joined_to(books, _entry_of(event, books.stood_for))],
                        "said_by": _said_by(event, of_payers),
                    }
                    for event in books.events
                    for row in event.rows
                ],
            )
        await db.execute(delete(OmittedRow).where(OmittedRow.user_id == user_id))
        db.add_all(
            OmittedRow(
                user_id=user_id,
                account_id=of.account_id,
                currency=of.currency,
                balance=of.balance,
                listed_until=of.listed_until,
                statement_end=of.statement.printed.end,
                file_id=of.statement.file_id,
                state=of.state,
                by_total=of.by_total,
            )
            for of in books.omitted
        )
        await db.execute(delete(HeldRow).where(HeldRow.user_id == user_id))
        if waiting := _held_rows(user_id, books, ids, _can_be(read, holding, books)):
            await db.execute(insert(HeldRow), waiting)
        file_accounts = [{"id": uuid4(), "user_id": user_id, **of} for of in file_accounts_of(user_id, books)]
        if file_accounts:
            await db.execute(insert(FileAccountRow), file_accounts)


async def _worked_out(
    db: AsyncSession, user_id: UUID, tried: typed.Hand | None = None, on: Sequence[ledger.Account] = ()
) -> tuple[Read, list[Said], Books]:
    """What the books follow from, and the books: nothing is written. `tried`: one more note, which is not kept, with
    the accounts `on` that it names."""
    base = (await users.settings_of(db, user_id)).base_currency
    rates = await pricing.stored_rates(db, user_id, base)
    read, holding = await _read_as_said(user_id)
    by_hand = await typed.load(db, user_id)
    if tried is not None:
        # As keeping it would leave them: the note among the entries, and its accounts spoken of.
        files = await files_of_accounts(user_id)
        spoken = {of.account_id for of in by_hand.known}
        new = [_spoken_anew(of, files.get(of.id, ())) for of in on if of.id not in spoken]
        by_hand = replace(
            by_hand,
            entries=[*by_hand.entries, tried],
            known=[*by_hand.known, *new],
            used=by_hand.used | {of.id for of in on},
        )
    books = books_of(
        user_id,
        base,
        read,
        _payer_words(holding),
        _row_words(holding, read),
        rates,
        by_hand,
        _pair_words(holding, read),
        _said_on(holding, read),
        _note_words(holding),
        matches.judged(holding)[1],
        twins.said_same(holding),
    )
    return read, holding, books


def _spoken_anew(of: ledger.Account, files: Sequence[UUID]) -> typed.Known:
    """What keeping a note writes of an account that nobody spoke of before."""
    nature = None if of.nature is None else of.nature.value
    file_id = files[0] if files else None
    return typed.Known(of.id, False, of.type, of.currency, of.name, nature, of.category, file_id, None, None, None)


async def as_kept(user_id: UUID) -> Books:
    """The books as `rebuild` would make them now. Nothing is written."""
    async with session() as db:
        _, _, books = await _worked_out(db, user_id)
    return books


async def with_note(user_id: UUID, note: typed.Hand, on: Sequence[ledger.Account]) -> Books:
    """The books as `rebuild` would make them with one more note, which names the accounts `on`. Nothing is written."""
    async with session() as db:
        _, _, books = await _worked_out(db, user_id, note, on)
    return books


def _held_rows(
    user_id: UUID, books: Books, ids: Mapping[UUID, UUID], can_be: Sequence[tuple[Held, Sequence[Event]]]
) -> list[dict]:
    """One row for each transaction that waits, of the first line of it that does."""
    memos = {entry.id: entry.memo for entry in books.entries}
    found = {}
    for of, events in sorted(can_be, key=lambda pair: pair[0].note.line):
        key = of.note.entry_id
        transaction_id = ids.get(key, key)
        found.setdefault(
            transaction_id,
            {
                "id": uuid4(),
                "user_id": user_id,
                "transaction_id": transaction_id,
                "why": of.why,
                "receipt": of.receipt,
                "memo": memos.get(key, ""),
                "account_id": of.note.account_id,
                "day": of.note.on,
                "money_in": of.note.money_in,
                "amount": of.note.amount,
                "currency": of.note.currency,
                "row_id": of.row_id,
                "may_be": [str(event.first.id) for event in events if of.row_id not in {row.id for row in event.rows}][
                    :OFFERED
                ],
            },
        )
    return list(found.values())


def _said_by(event: Event, of_payers: Mapping[tuple[str, bool], Word]) -> str:
    """Who said what a movement is."""
    if event.stated:
        return "person"
    word = speaks(event.rows, of_payers)
    if word is None or word.category is Category.TO_CONFIRM:
        return ""
    return "payer" if word.by_person else "model"


def _entry_of(event: Event, stood_for: Mapping[UUID, UUID]) -> UUID:
    """The id that the entry of an event was booked with: that of the typed one that stands for it, or of the side of a
    transfer that the money left."""
    if typed_id := stood_for.get(event.id):
        return typed_id
    return event.other.id if event.other is not None and event.first.money_in else event.id


def _joined_to(books: Books, entry_id: UUID) -> UUID:
    return books.joined.get(entry_id, entry_id)


def _subjects(rows: Sequence[Row], first: Mapping[UUID, extraction.RowState]) -> dict[UUID, str]:
    """What a person's word on one movement is kept under: what the movement says, so that the word holds when its
    file is read or uploaded again and has new rows. Of a file that was read again, it is what the movement was read
    as the `first` time. Two that say the same in one file are told apart by their order.
    """

    def says_of(row: Row) -> str:
        was = first.get(row.id)
        if was is None or not _can_be_booked(was):
            on, money_in, amount, currency, text = row.on, row.money_in, row.amount, row.currency, row.text
        else:
            on, money_in, amount, text = was.date, was.direction == "in", was.amount, was.text
            currency = was.currency or row.currency
        return f"{on} {'in' if money_in else 'out'} {amount} {currency} {payer(text)}"

    seen: Counter[tuple] = Counter()
    subjects = {}
    for row in sorted(rows, key=lambda row: row.position):
        says = says_of(row)
        seen[(row.file_id, says)] += 1
        subjects[row.id] = f"row {seen[(row.file_id, says)]} {says}"
    return subjects


def movements_of(read: Read) -> list[payers.Movement]:
    """The rows as the question about their payers shows them."""
    of_reading = {(of.reading_account_id, of.currency): of for of in read.listings}
    movements = []
    for row in read.rows:
        listing = of_reading[(row.reading_account_id, row.currency)]
        label = " ".join(filter(None, (listing.institution, listing.number))) or "account"
        movements.append(payers.Movement(row, label, listing.card))
    return movements


async def judge_payers(user_id: UUID, *, again: bool = False) -> int:
    """Ask the model for the payers that nobody has judged, and with `again` for every payer that no person said.
    Answers how many it judged. The call holds no transaction."""
    async with session() as db:
        settings = await users.settings_of(db, user_id)
    if not settings.ai_classification:
        return 0
    movements = movements_of(await _read(user_id))
    holding = await words.holding(user_id)
    of_payers = _payer_words(holding)
    judged = await payers.ask(
        movements, {of: word.category for of, word in of_payers.items() if word.by_person or not again}
    )
    if not judged:
        return 0
    before = {of.subject: of.value["category"] for of in holding if of.aspect is Aspect.CATEGORY and not of.by_person}
    new = [
        New(subject, Aspect.CATEGORY, {"category": category.value, "account": None}, why[:500])
        for (name, money_in), (category, why) in judged.items()
        if before.get(subject := _payer_subject(name, money_in, by_person=False)) != category.value
    ]
    async with session() as db:
        # These are the model's own words: a word of a person is kept beside them, and stays.
        await words.add(db, user_id, new, by_person=False)
    return len(judged)


async def taken_in(user_id: UUID, file_id: UUID) -> None:
    """Mark that the books have this reading of the file."""
    async with session() as db:
        await db.execute(upsert(BookedFile).values(file_id=file_id, user_id=user_id).on_conflict_do_nothing())


@dataclass(frozen=True)
class Answer:
    """What a person says of the movement of a row, or of its payer."""

    row_id: UUID
    category: Category | None  # None takes the word back
    for_payer: bool = False  # True: it holds for every movement of the payer of this row
    account: str | None = None  # an account of the category, named by the person: it is there from then on


def _said_of_payer(row: Row, words: Mapping[tuple[str, bool], Word], category: Category | None) -> str:
    """The payer that a word on the payer of a row is of: the one that a picture names, else the printed one. A word is
    taken back where it is."""
    name = payer_of(row)
    if category is None and word_on(row, words) is not words.get((name, row.money_in)):
        name = payer(row.text)
    return name


async def say(
    user_id: UUID, answers: Sequence[Answer], *, transaction_id: UUID | None = None, also: Sequence[New] = ()
) -> None:
    """Keep the words of a person, then work the books out once. One row that is not theirs: none is kept. `also`:
    words of the same act that are on no row."""
    read = await _read(user_id)
    rows = {row.id: row for row in read.rows}
    if any(answer.row_id not in rows for answer in answers):
        raise NotFound("Row not found")
    if any(of.account and (of.category is None or CATEGORIES[of.category].type is None) for of in answers):
        raise Invalid("Only an income, a spending, a loan or an investment can have an account of its own")
    holding = await words.holding(user_id)
    of_payers = _payer_words(holding)
    said = []
    for answer in answers:
        row = rows[answer.row_id]
        name = _said_of_payer(row, of_payers, answer.category)
        of_payer = _payer_subject(name, row.money_in, by_person=True)
        subject = of_payer if answer.for_payer else read.subjects[row.id]
        value = None if answer.category is None else {"category": answer.category.value, "account": answer.account}
        said.append(New(subject, Aspect.CATEGORY, value))
        if not answer.for_payer:  # what a movement is, said as one, takes the split of it back
            said += [New(subject, Aspect.SPLIT, None), New(subject, Aspect.CASH, None)]
    act = words.changes(holding, [*said, *also])
    async with session() as db:
        await words.add(db, user_id, act, by_person=True, transaction_id=transaction_id)
    await rebuild(user_id, "answer")


@dataclass(frozen=True)
class PayeeRule:
    """What a person said every movement of a payee is. It holds for those that later files list, and a word on one
    movement wins over it."""

    id: UUID  # of the word that says it
    payee: str  # as `payer` reads it from the text of a row
    money_in: bool
    category: Category
    account: str | None


def _rules(holding: Sequence[Said]) -> list[Said]:
    return [of for of in holding if of.aspect is Aspect.CATEGORY and of.subject.startswith("said ")]


async def payee_rules(user_id: UUID) -> list[PayeeRule]:
    """The latest said first."""
    found = []
    for of in sorted(_rules(await words.holding(user_id)), key=lambda of: -of.number):
        way, _, name = of.subject.removeprefix("said ").partition(" ")
        found.append(PayeeRule(of.id, name, way == "in", Category(of.value["category"]), of.value["account"]))
    return found


async def forget_rule(user_id: UUID, rule_id: UUID) -> None:
    """Take back what a person said of a payee: what they said of it before holds again, else the model's word."""
    of = next((of for of in _rules(await words.holding(user_id)) if of.id == rule_id), None)
    if of is None:
        raise NotFound("There is no such rule of yours")
    # `of` itself can be a word that took a later one back: what holds is the last of the words that still stand.
    *earlier, holds = words.standing(await words.of_subjects(user_id, [of.subject]))[of.subject, of.aspect]
    before = earlier[-1].value if earlier else None
    async with session() as db:
        await words.add(db, user_id, [New(of.subject, of.aspect, before, undoes=holds.number)], by_person=True)
    await rebuild(user_id, "undo")


async def named_accounts(user_id: UUID) -> dict[Category, list[str]]:
    """The accounts that the person has named, by their category. A debt that they made is one of loan principal."""
    found: defaultdict[Category, set[str]] = defaultdict(set)
    async with session() as db:
        known = await typed.known(db, user_id)
    for of in known:
        if of.made and of.type is AccountType.LIABILITY and of.kind in _LOAN_KINDS:
            found[Category.LOAN_PRINCIPAL].add(of.name or of.known_as)
    for of in await words.holding(user_id):
        parts = of.value if of.aspect is Aspect.SPLIT else [of.value] if of.aspect is Aspect.CATEGORY else []
        for part in parts:
            if part["account"]:
                found[Category(part["category"])].add(part["account"])
    return {category: sorted(names) for category, names in found.items()}


async def resolutions(user_id: UUID, *, limit: int, offset: int) -> list[Resolution]:
    query = select(ResolutionRow).where(ResolutionRow.user_id == user_id)
    async with session() as db:
        return [
            Resolution(
                of.row_id,
                of.account_id,
                of.event_id,
                of.other_event_id,
                of.reason,
                of.typed_id,
                of.transaction_id,
                of.said_by,
            )
            for of in await db.scalars(query.order_by(ResolutionRow.row_id).limit(limit).offset(offset))
        ]


async def filed_row(user_id: UUID, row_id: UUID) -> tuple[UUID, str]:
    """The transaction that a row in the books is booked in, and who said what it is: "" nobody."""
    query = select(ResolutionRow.transaction_id, ResolutionRow.said_by).where(
        ResolutionRow.user_id == user_id, ResolutionRow.row_id == row_id
    )
    async with session() as db:
        return (await db.execute(query)).one()._tuple()


async def rows_of_transactions(
    user_id: UUID, transaction_ids: Sequence[UUID], *, on: UUID | None = None
) -> dict[UUID, list[UUID]]:
    """The source rows of each of these transactions: two files that both list the movement each have a row of it, a
    transfer has those of both sides, and a typed entry has the rows that it stands for. `on`: only those of the rows
    that are on this own account."""
    key = ResolutionRow.transaction_id
    query = select(key, ResolutionRow.row_id).where(ResolutionRow.user_id == user_id, key.in_(transaction_ids))
    if on is not None:
        query = query.where(ResolutionRow.account_id == on)
    found: defaultdict[UUID, list[UUID]] = defaultdict(list)
    async with session() as db:
        for transaction_id, row_id in await db.execute(query.order_by(ResolutionRow.row_id)):
            found[transaction_id].append(row_id)
    return found


async def waiting(user_id: UUID) -> list[HeldRow]:
    """The notes and receipts that are not counted until a person answers."""
    async with session() as db:
        query = select(HeldRow).where(HeldRow.user_id == user_id).order_by(HeldRow.day, HeldRow.transaction_id)
        return list(await db.scalars(query))


async def files_of_accounts(user_id: UUID) -> dict[UUID, list[UUID]]:
    """The files of each own account."""
    found: defaultdict[UUID, list[UUID]] = defaultdict(list)
    query = select(FileAccountRow.account_id, FileAccountRow.file_id).where(FileAccountRow.user_id == user_id)
    async with session() as db:
        for account_id, file_id in await db.execute(query.distinct().order_by(FileAccountRow.file_id)):
            found[account_id].append(file_id)
    return found


async def reading_anew(user_id: UUID, file_id: UUID) -> None:
    """The file is to be read again: the books hold its old reading until the new one is in, and say not yet."""
    async with session() as db:
        await db.execute(delete(BookedFile).where(BookedFile.user_id == user_id, BookedFile.file_id == file_id))


async def not_booked(file_ids: Sequence[UUID]) -> list[UUID]:
    """Of these files, the ones that the books have not taken in."""
    async with session() as db:
        booked = set(await db.scalars(select(BookedFile.file_id).where(BookedFile.file_id.in_(file_ids))))
    return [file_id for file_id in file_ids if file_id not in booked]


async def holders(user_id: UUID) -> dict[UUID, Holder]:
    """`holders_of` the files of a user that are in the books."""
    async with session() as db:
        found = list(await db.scalars(select(FileAccountRow).where(FileAccountRow.user_id == user_id)))
    return holders_of(found, await ledger.accounts(user_id))


async def row_accounts(user_id: UUID) -> dict[UUID, str]:
    """The name of the own account that each row in the books is on. A receipt that a statement lists has no account
    of its own: its row is on the account that paid."""
    names = {of.id: of.name for of in await ledger.accounts(user_id)}
    query = select(ResolutionRow.row_id, ResolutionRow.account_id).where(ResolutionRow.user_id == user_id)
    async with session() as db:
        return {row_id: names[account_id] for row_id, account_id in await db.execute(query) if account_id in names}


async def booked_files(user_id: UUID) -> set[UUID]:
    async with session() as db:
        return set(await db.scalars(select(BookedFile.file_id).where(BookedFile.user_id == user_id)))
