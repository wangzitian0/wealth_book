"""All steps for one user: read the rows, say which are one event, say what each was, and make the entries follow."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from uuid import UUID, uuid4, uuid5

from sqlalchemy import ForeignKey, String, UniqueConstraint, delete, func, insert, select
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book import extraction, ledger, pricing
from wealth_book.book import payers
from wealth_book.book.accounts import Listing, OwnAccount, Printed, own_accounts
from wealth_book.book.categories import CATEGORIES, Category
from wealth_book.book.postings import Book, Entry, Line, Side
from wealth_book.book.resolution import NAMESPACE, Event, Row, Word, events_of, judge, pair_transfers, payer
from wealth_book.ledger import AccountType, Nature
from wealth_book.platform import users
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, session
from wealth_book.platform.errors import NotFound


class ResolutionRow(OwnedMixin, Base):
    """The event that a row is of. It is worked out from all rows, so it is replaced and never repaired."""

    __tablename__ = "resolutions"

    row_id: Mapped[UUID] = mapped_column(ForeignKey("source_rows.id", ondelete="CASCADE"), primary_key=True)
    account_id: Mapped[UUID]  # the own account
    event_id: Mapped[UUID]
    other_event_id: Mapped[UUID | None]  # the other side of a transfer, on another own account
    reason: Mapped[str]


class FileAccountRow(IdMixin, OwnedMixin, Base):
    """Which own account a file is of, and how that is known. Worked out again each time."""

    __tablename__ = "file_accounts"

    file_id: Mapped[UUID] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[UUID]
    currency: Mapped[str] = mapped_column(String(3))
    how: Mapped[str]


class Judgement(IdMixin, OwnedMixin, Base):
    """What a payer is, or what one row is. The word of a person stays; the word of the model gives way to it."""

    __tablename__ = "judgements"
    __table_args__ = (UniqueConstraint("user_id", "subject"),)

    subject: Mapped[str]  # "in PAYER", "out PAYER" or "row <id>"
    category: Mapped[str]
    reason: Mapped[str]
    by_person: Mapped[bool]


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


@dataclass(frozen=True)
class _Read:
    """What the files of a user say, as the books take it."""

    listings: list[Listing]
    rows: list[Row]  # without their own accounts


async def _read(user_id: UUID, base: str) -> _Read:
    """Every row that says a day, a direction and an amount; a currency that a file leaves out is the base currency."""
    headers = await extraction.headers(user_id)
    # Files are read side by side: a row of a reading that landed after the headers waits for the job of that file.
    listed = {header.account_id for header in headers}
    rows, unsaid = [], set[UUID]()
    for of in await extraction.rows(user_id, limit=None, offset=0):
        if of.account_id not in listed or of.date is None or of.direction is None or not of.amount:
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
                currency=of.currency or base,
                text=of.text,
                position=of.position,
            )
        )
    of_listing: defaultdict[tuple[UUID, str], list[Row]] = defaultdict(list)
    for row in rows:
        of_listing[(row.reading_account_id, row.currency)].append(row)
    order = {file_id: place for place, file_id in enumerate(dict.fromkeys(header.file_id for header in headers))}
    listings = []
    for header in headers:
        ends: defaultdict[str, dict] = defaultdict(dict)
        for balance in header.balances:
            ends[balance.currency or base][balance.kind] = balance
        currencies = {currency for account, currency in of_listing if account == header.account_id}
        currencies |= {currency for currency, found in ends.items() if _printed(found, []) is not None}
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
                    rows=tuple((row.on, row.amount if row.money_in else -row.amount) for row in own),
                    printed=_printed(ends.get(currency, {}), own),
                    currency_said=header.account_id not in unsaid,
                )
            )
    return _Read(listings, rows)


def _printed(ends: dict, rows: Sequence[Row]) -> Printed | None:
    """Both balances and the days that they are of; a day that is not printed is that of the first or last row."""
    opening, closing = ends.get("opening"), ends.get("closing")
    if opening is None or closing is None:
        return None
    days = sorted(row.on for row in rows)
    start = opening.on or (days[0] if days else None)
    end = closing.on or (days[-1] if days else None)
    if start is None or end is None:
        return None
    return Printed(start, end, opening.amount, closing.amount)


def _name(account: OwnAccount) -> str:
    kind = "card" if account.card else "account"
    return " ".join(filter(None, (account.institution, account.number))) or f"Unnamed {kind}"


def _ledger_id(user_id: UUID, key: str) -> UUID:
    return uuid5(NAMESPACE, f"{user_id} account {key}")


# Each side that is not a category: the name, the type, what it is, and whether what is on it is to confirm.
_SIDES: dict[Side, tuple[str, AccountType, Nature | None, bool]] = {
    Side.IN_TRANSIT: ("Money in transit", AccountType.ASSET, Nature.IN_TRANSIT, True),
    Side.OUTSIDE: ("Own accounts outside these books", AccountType.ASSET, Nature.OUTSIDE, True),
    Side.CARD_BILL: ("Expense - Card Bills", AccountType.EXPENSE, None, True),
    Side.OPENING: ("Opening balances", AccountType.EQUITY, None, True),
    Side.UNEXPLAINED: ("Unexplained, no file covers these days", AccountType.EQUITY, None, False),
    Side.ON_STATEMENT: ("Unexplained on statements", AccountType.EXPENSE, None, False),
    Side.CONFIRM_INCOME: ("Income - To Confirm", AccountType.INCOME, None, False),
    Side.CONFIRM_EXPENSE: ("Expense - To Confirm", AccountType.EXPENSE, None, False),
    Side.FX_GAIN: ("Income - Exchange Differences", AccountType.INCOME, None, True),
    Side.FX_LOSS: ("Expense - Exchange Differences", AccountType.EXPENSE, None, True),
}


def _other_account(user_id: UUID, base: str, of: Side | Category, currency: str) -> ledger.Account:
    """The account of a category or of another side, one for each currency."""
    if of is Side.IN_TRANSIT:
        currency = base
    if isinstance(of, Side):
        name, kind, nature, confirmed = _SIDES[of]
    else:
        category = CATEGORIES[of]
        name, kind, nature, confirmed = category.account, category.type, category.nature, True
    return ledger.Account(_ledger_id(user_id, f"{of.value}:{currency}"), kind, nature, name, currency, confirmed)


def _category(of: UUID | Side | Category) -> str | None:
    if isinstance(of, Category):
        return of.value
    return Category.TO_CONFIRM.value if of in (Side.CONFIRM_INCOME, Side.CONFIRM_EXPENSE) else None


def _derived(
    user_id: UUID, base: str, own: dict[UUID, ledger.Account], entries: Sequence[Entry]
) -> tuple[list[ledger.Account], list[ledger.Entry]]:
    accounts = dict(own)

    def line(of: Line) -> ledger.Line:
        if isinstance(of.of, UUID):
            account = own[of.of]
        else:
            account = _other_account(user_id, base, of.of, of.currency)
            accounts[account.id] = account
        return ledger.Line(account.id, of.direction, of.amount, of.currency, of.rate, _category(of.of))

    derived = [
        ledger.Entry(
            entry.id,
            entry.on,
            entry.memo,
            entry.source,
            base,
            tuple(line(of) for of in entry.lines),
            *(entry.gap or (None, None)),
        )
        for entry in entries
    ]
    return list(accounts.values()), derived


def _reason(event: Event) -> str:
    if event.other is not None:
        return "exchange between own accounts" if event.exchanged else "transfer between own accounts"
    files = len({row.file_id for row in event.rows})
    return f"the same day and amount in {files} files" if files > 1 else ""


async def _judgements(user_id: UUID) -> list[Judgement]:
    async with session() as db:
        return list(await db.scalars(select(Judgement).where(Judgement.user_id == user_id)))


def _payer_words(judged: Sequence[Judgement]) -> dict[tuple[str, bool], Word]:
    words = {}
    for of in judged:
        kind, _, name = of.subject.partition(" ")
        if kind != "row":
            words[(name, kind == "in")] = Word(Category(of.category), of.by_person)
    return words


async def rebuild(user_id: UUID) -> None:
    """Make the accounts and entries of the user follow from all rows of all files. Calls no model."""
    async with session() as db:
        # Many files of one upload finish at once: one rebuild of a user at a time, and each reads what is there then.
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"book:{user_id}", 0))))
        base = (await users.settings_of(db, user_id)).base_currency
        rates = await pricing.stored_rates(db, user_id, base)
        read = await _read(user_id, base)

        own: dict[UUID, ledger.Account] = {}
        of_listing: dict[tuple[UUID, str], UUID] = {}
        printed: dict[UUID, list[Listing]] = {}
        file_accounts = []
        for account in own_accounts(read.listings):
            key = _ledger_id(user_id, account.key)
            kind, nature = (AccountType.LIABILITY, Nature.CARD) if account.card else (AccountType.ASSET, Nature.BANK)
            own[key] = ledger.Account(key, kind, nature, _name(account), account.currency, account.confirmed)
            printed[key] = account.listings
            for listing in account.listings:
                of_listing[(listing.reading_account_id, listing.currency)] = key
                file_accounts.append(
                    {
                        "id": uuid4(),
                        "user_id": user_id,
                        "file_id": listing.file_id,
                        "account_id": key,
                        "currency": listing.currency,
                        "how": account.how,
                    }
                )
        rows = [replace(row, account_id=of_listing[(row.reading_account_id, row.currency)]) for row in read.rows]

        events = events_of(rows)
        judged = list(await db.scalars(select(Judgement).where(Judgement.user_id == user_id)))
        said = {
            UUID(of.subject.removeprefix("row ")): Category(of.category)
            for of in judged
            if of.subject.startswith("row ")
        }
        judge(events, _payer_words(judged), said)
        book = Book(base, lambda currency, on: pricing.rate_of(rates.get(currency), on))
        pair_transfers(events, book.value)

        await ledger.replace(db, user_id, *_derived(user_id, base, own, book.entries(events, printed)))
        await db.execute(delete(ResolutionRow).where(ResolutionRow.user_id == user_id))
        await db.execute(delete(FileAccountRow).where(FileAccountRow.user_id == user_id))
        if events:
            await db.execute(
                insert(ResolutionRow),
                [
                    {
                        "row_id": row.id,
                        "user_id": user_id,
                        "account_id": row.account_id,
                        "event_id": event.id,
                        "other_event_id": event.other.id if event.other else None,
                        "reason": _reason(event),
                    }
                    for event in events
                    for row in event.rows
                ],
            )
        if file_accounts:
            await db.execute(insert(FileAccountRow), file_accounts)


async def judge_payers(user_id: UUID) -> None:
    """Ask the model for the payers that nobody has judged. The call holds no transaction."""
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
    read = await _read(user_id, base)
    of_reading = {(of.reading_account_id, of.currency): of for of in read.listings}
    movements = []
    for row in read.rows:
        listing = of_reading[(row.reading_account_id, row.currency)]
        label = " ".join(filter(None, (listing.institution, listing.number))) or "account"
        movements.append(payers.Movement(row, label, listing.card))
    known = set(_payer_words(await _judgements(user_id)))
    judged = await payers.ask(movements, known)
    if not judged:
        return
    async with session() as db:
        await db.execute(
            upsert(Judgement)
            .values(
                [
                    {
                        "id": uuid4(),
                        "user_id": user_id,
                        "subject": f"{'in' if money_in else 'out'} {name}",
                        "category": category.value,
                        "reason": why[:500],
                        "by_person": False,
                    }
                    for (name, money_in), (category, why) in judged.items()
                ]
            )
            .on_conflict_do_nothing()
        )


async def file_was_read(user_id: UUID, file_id: UUID) -> None:
    """The step of the books after a file was read or failed. Nobody presses anything.

    The last file of an upload asks what the payers are, with all of them in front of the model.
    """
    if not await extraction.is_reading(user_id):
        await judge_payers(user_id)
    await rebuild(user_id)
    async with session() as db:
        await db.execute(upsert(BookedFile).values(file_id=file_id, user_id=user_id).on_conflict_do_nothing())


async def say(user_id: UUID, row_id: UUID, category: Category | None, *, for_payer: bool) -> None:
    """Keep the word of a person on one movement, or on its payer. `None` takes it back."""
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
    row = next((row for row in (await _read(user_id, base)).rows if row.id == row_id), None)
    if row is None:
        raise NotFound("Row not found")
    subject = f"{'in' if row.money_in else 'out'} {payer(row.text)}" if for_payer else f"row {row.id}"
    async with session() as db:
        if category is None:
            await db.execute(delete(Judgement).where(Judgement.user_id == user_id, Judgement.subject == subject))
        else:
            word = {"category": category.value, "reason": "", "by_person": True}
            await db.execute(
                upsert(Judgement)
                .values(id=uuid4(), user_id=user_id, subject=subject, **word)
                .on_conflict_do_update(index_elements=["user_id", "subject"], set_=word)
            )
    await rebuild(user_id)


async def resolutions(user_id: UUID, *, limit: int, offset: int) -> list[Resolution]:
    query = select(ResolutionRow).where(ResolutionRow.user_id == user_id)
    async with session() as db:
        return [
            Resolution(of.row_id, of.account_id, of.event_id, of.other_event_id, of.reason)
            for of in await db.scalars(query.order_by(ResolutionRow.row_id).limit(limit).offset(offset))
        ]


async def files_of_accounts(user_id: UUID) -> dict[UUID, list[UUID]]:
    """The files of each own account."""
    found: defaultdict[UUID, list[UUID]] = defaultdict(list)
    query = select(FileAccountRow.account_id, FileAccountRow.file_id).where(FileAccountRow.user_id == user_id)
    async with session() as db:
        for account_id, file_id in await db.execute(query.distinct().order_by(FileAccountRow.file_id)):
            found[account_id].append(file_id)
    return found


async def booked_files(user_id: UUID) -> set[UUID]:
    async with session() as db:
        return set(await db.scalars(select(BookedFile.file_id).where(BookedFile.user_id == user_id)))
