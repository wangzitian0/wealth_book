"""What a person types into the books, and takes back."""

from calendar import monthrange
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from wealth_book import ledger, pricing
from wealth_book.book import books, kinds, typed, words
from wealth_book.book.resolution import NEAR, Row
from wealth_book.book.words import Aspect, New
from wealth_book.money import Currency
from wealth_book.platform import users
from wealth_book.platform.database import session
from wealth_book.platform.errors import Conflict, Invalid, NotFound

_Nature = ledger.Nature
ZERO = Decimal(0)
_BY_TYPE = {
    ledger.AccountType.ASSET: (
        _Nature.BANK,
        _Nature.INVESTMENT,
        _Nature.FUND,
        _Nature.RESTRICTED_COMPENSATION,
        _Nature.PROPERTY,
        _Nature.INVESTMENT_PROPERTY,
        _Nature.RETIREMENT_AND_INSURANCE,
        _Nature.RECEIVABLE,
        _Nature.OTHER_ASSET,
        _Nature.TAX_RECEIVABLE,
    ),
    ledger.AccountType.LIABILITY: (
        _Nature.CARD,
        _Nature.LOAN,
        _Nature.MORTGAGE,
        _Nature.TAX_PAYABLE,
        _Nature.OTHER_LIABILITY,
    ),
    ledger.AccountType.EQUITY: (_Nature.OWNER_EQUITY,),
    ledger.AccountType.INCOME: (
        _Nature.OPERATING_INCOME,
        _Nature.INTEREST_INCOME,
        _Nature.DIVIDEND_INCOME,
        _Nature.INVESTMENT_GAIN,
        _Nature.FX_GAIN,
    ),
    ledger.AccountType.EXPENSE: (
        _Nature.OPERATING_EXPENSE,
        _Nature.INTEREST_EXPENSE,
        _Nature.INVESTMENT_FEE,
        _Nature.WITHHOLDING_TAX,
        _Nature.INVESTMENT_LOSS,
        _Nature.FX_LOSS,
    ),
}
# What a person can say an account is, and of which type such an account is.
KINDS = {kind: type_ for type_, kinds_of_it in _BY_TYPE.items() for kind in kinds_of_it}


@dataclass(frozen=True)
class NewLine:
    account_id: UUID | None  # None: not said what the money was for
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


async def speak_of(
    db: AsyncSession, user_id: UUID, account: ledger.Account, files: Sequence[UUID]
) -> typed.AccountWord:
    """Keep what an account is, so that it is there also when no file gives rise to it."""
    query = select(typed.AccountWord).where(
        typed.AccountWord.user_id == user_id, typed.AccountWord.account_id == account.id
    )
    word = await db.scalar(query)
    if word is None:
        word = typed.AccountWord(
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
        db.add(word)
    return word


async def _keep(
    user_id: UUID,
    entries: Sequence[ledger.Entry],
    accounts: Mapping[UUID, ledger.Account],
    replaced: Collection[UUID] = (),
    draft: bool = False,
    month_only: bool = False,
    said_rates: Sequence[Decimal | None] = (),
) -> None:
    """Keep typed entries and what their accounts are, and book anew. `replaced` are typed entries that they void.
    `said_rates`: by line, the rate that the person typed. A rate that was looked up is not kept, so that the entry
    follows a close that is corrected or fetched later."""
    files = await books.files_of_accounts(user_id)
    async with session() as db:
        for account_id in {line.account_id for entry in entries for line in entry.lines}:
            await speak_of(db, user_id, accounts[account_id], files.get(account_id, ()))
        if replaced:
            earlier = update(typed.TypedEntry).where(
                typed.TypedEntry.user_id == user_id, typed.TypedEntry.id.in_(replaced)
            )
            await db.execute(earlier.values(void_reason="A later opening balance replaced it"))
        for entry in entries:
            db.add(
                typed.TypedEntry(
                    id=entry.id,
                    user_id=user_id,
                    day=entry.day,
                    memo=entry.memo,
                    base_currency=entry.base_currency,
                    draft=draft,
                    month_only=month_only,
                )
            )
            await db.flush()
            for position, line in enumerate(entry.lines, start=1):
                db.add(
                    typed.TypedLine(
                        entry_id=entry.id,
                        position=position,
                        account_id=line.account_id,
                        direction=line.direction.value,
                        amount=line.amount,
                        currency=line.currency,
                        rate=said_rates[position - 1] if said_rates else None,
                    )
                )
    await books.rebuild(user_id, "typed")


async def set_opening_balances(user_id: UUID, day: date, amounts: Mapping[UUID, Decimal], memo: str) -> None:
    """What each account held, or what was owed on it, at the start of a day. Each is an entry of its own, which
    replaces the one typed for that account before. All are kept, or none, and the books are worked out once."""
    accounts = await _accounts(user_id, *amounts)
    base = await _base_of(user_id)
    _, before = await ledger.journal(user_id, until=date.max)
    grows = (ledger.AccountType.ASSET, ledger.AccountType.EXPENSE)
    entries, replaced, spoken = [], [], {}
    for account_id, amount in amounts.items():
        account = accounts[account_id]
        other = books.opening_account(user_id, base, account.currency)
        rate = await _rate_of(user_id, base, account.currency, day)
        way = ledger.Direction.DEBIT if account.type in grows else ledger.Direction.CREDIT
        back = ledger.Direction.CREDIT if way is ledger.Direction.DEBIT else ledger.Direction.DEBIT
        entry_id = uuid4()
        lines = tuple(
            ledger.Line(of, direction, amount, account.currency, rate)
            for of, direction in ((account.id, way), (other.id, back))
        )
        entries.append(ledger.Entry(entry_id, day, memo, entry_id, base, lines, typed=True))
        replaced += [
            of.id for of in before if of.typed and {at.account_id for at in of.lines} == {account.id, other.id}
        ]
        spoken |= {account.id: account, other.id: other}
    await _keep(user_id, entries, spoken, replaced)


def _month_end(day: date) -> date:
    return day.replace(day=monthrange(day.year, day.month)[1])


async def _placed(
    user_id: UUID, base: str, lines: Sequence[NewLine]
) -> tuple[list[tuple[NewLine, UUID]], dict[UUID, ledger.Account]]:
    """Each line with its account: the one that the person named, else that of what is to confirm. With them, the
    accounts of the user and those of what is to confirm."""
    accounts = {account.id: account for account in await ledger.accounts(user_id)}
    if any(line.account_id is not None and line.account_id not in accounts for line in lines):
        raise NotFound("There is no such account of yours")
    said = {accounts[line.account_id].currency for line in lines if line.account_id is not None}
    placed = []
    for line in lines:
        account_id = line.account_id
        if account_id is None:  # a note needs no category: what it was for is to confirm
            if len(said) != 1:
                raise Invalid("Say which account the money is of")
            account = books.to_confirm_account(user_id, base, line.direction is ledger.Direction.CREDIT, *said)
            accounts[account.id], account_id = account, account.id
        placed.append((line, account_id))
    return placed, accounts


async def type_entry(
    user_id: UUID,
    day: date,
    memo: str,
    lines: Sequence[NewLine],
    draft: bool = False,
    month_only: bool = False,
    counterparty: str | None = None,
) -> UUID:
    """Keep the entry that a person typed, and book anew. Its debits equal its credits. A draft is kept and booked
    nowhere until it is posted. Of an entry of a month alone, `day` is any day of it: it is kept as its last."""
    day = _month_end(day) if month_only else day
    base = await _base_of(user_id)
    placed, accounts = await _placed(user_id, base, lines)
    typed_lines = []
    for line, account_id in placed:
        currency = accounts[account_id].currency
        rate = None if currency == base else line.rate or await _rate_of(user_id, base, currency, day)
        typed_lines.append(ledger.Line(account_id, line.direction, line.amount, currency, rate))
    entry_id = uuid4()
    entry = ledger.Entry(entry_id, day, memo, entry_id, base, tuple(typed_lines), typed=True)
    if not ledger.balanced(entry):
        raise Invalid(f"The debits and credits of the entry of {day} differ")
    if counterparty:
        async with session() as db:
            said = words.New(books.note_subject(entry_id), words.Aspect.COUNTERPARTY, counterparty)
            await words.add(db, user_id, [said], by_person=True)
    said_rates = [None if accounts[account_id].currency == base else line.rate for line, account_id in placed]
    await _keep(user_id, [entry], accounts, draft=draft, month_only=month_only, said_rates=said_rates)
    return entry_id


@dataclass(frozen=True)
class Foreseen:
    """What the books would make of a note that is not kept yet."""

    outcome: str  # "line": it is a line of a file; "waits": counted nowhere until answered; "counted": as it is typed
    # Of one that waits: "covered" or "alike", as of those that are kept. Of one that is counted: "fills", where it is
    # exactly what the records did not add up to.
    why: str = ""
    row: Row | None = None  # the line that it is, or that it looks like


async def foresee(user_id: UUID, day: date, lines: Sequence[NewLine], month_only: bool = False) -> Foreseen:
    """What `type_entry` of these lines would lead to, worked out by the same books and kept nowhere."""
    day = _month_end(day) if month_only else day
    base = await _base_of(user_id)
    placed, accounts = await _placed(user_id, base, lines)
    on = [accounts[account_id] for _, account_id in placed]
    said = tuple(
        typed.HandLine(of.id, line.direction, line.amount, of.currency)
        for (line, _), of in zip(placed, on, strict=True)
    )
    note_id = uuid4()
    lines_of_it = tuple(ledger.Line(of.account_id, of.direction, of.amount, of.currency) for of in said)
    if not ledger.balanced(ledger.Entry(note_id, day, "", note_id, base, lines_of_it, typed=True)):
        raise Invalid(f"The debits and credits of the entry of {day} differ")
    found = await books.with_note(user_id, typed.Hand(note_id, day, "", base, said, month_only=month_only), on)
    if waiting := next((of for of in found.held if of.note.entry_id == note_id), None):
        rows = {row.id: row for event in found.events for row in event.rows}
        return Foreseen("waits", waiting.why, rows.get(waiting.row_id))
    of_note = (event for event in found.events if found.stood_for.get(event.id) == note_id)
    if event := next(of_note, None):
        return Foreseen("line", row=event.first)
    closed = _gaps(await books.as_kept(user_id)) - _gaps(found)
    return Foreseen("counted", "fills" if closed else "")


def _gaps(found: books.Books) -> set[UUID]:
    """The entries of what no record says."""
    unexplained = {account.id for account in found.accounts if account.nature is _Nature.UNEXPLAINED}
    return {entry.id for entry in found.entries if any(line.account_id in unexplained for line in entry.lines)}


async def month_notes(user_id: UUID) -> dict[UUID, date]:
    """The entries of a month alone, each with the day that stands for it."""
    of_user = select(typed.TypedEntry.id, typed.TypedEntry.day).where(
        typed.TypedEntry.user_id == user_id, typed.TypedEntry.month_only
    )
    async with session() as db:
        return dict((await db.execute(of_user)).all())


@dataclass(frozen=True)
class NotedTotal:
    """A total that a person noted, and what of it the records leave unexplained."""

    id: UUID
    account_id: UUID
    first_day: date
    last_day: date
    change: Decimal  # of what the account held, or of what was owed on it
    currency: str
    used: bool  # False: statements say these months, so the total is not looked at
    unexplained: Decimal  # of `change`, what no record says


async def note_total(user_id: UUID, account_id: UUID, first: date, last: date, change: Decimal) -> UUID:
    """Keep what a person says an account changed by from the month of `first` to that of `last`, and book anew."""
    account = (await _accounts(user_id, account_id))[account_id]
    money = (ledger.AccountType.ASSET, ledger.AccountType.LIABILITY)
    # What securities are worth comes from the lists of them, not from a total.
    if account.type not in money or account.nature in (_Nature.IN_TRANSIT, _Nature.OUTSIDE, *ledger.SECURITIES):
        raise Invalid("A total is of an account that holds money, or that money is owed on")
    first_day, last_day = first.replace(day=1), _month_end(last)
    if first_day > last_day:
        raise Invalid("The first month is after the last one")
    files = await books.files_of_accounts(user_id)
    total_id = uuid4()
    async with session() as db:
        if any(
            of.account_id == account_id and of.first_day <= last_day and of.last_day >= first_day
            for of in await typed.totals(db, user_id)
        ):
            raise Conflict(f"There is a total of {account.name} for those months already: take it back first")
        await speak_of(db, user_id, account, files.get(account_id, ()))
        db.add(
            typed.NotedTotal(
                id=total_id,
                user_id=user_id,
                account_id=account_id,
                first_day=first_day,
                last_day=last_day,
                change=change,
                currency=account.currency,
            )
        )
    await books.rebuild(user_id, "typed")
    return total_id


async def void_total(user_id: UUID, total_id: UUID) -> None:
    async with session() as db:
        total = await db.get(typed.NotedTotal, total_id, with_for_update=True)
        if total is None or total.user_id != user_id or total.void_reason is not None:
            raise NotFound("There is no such total of yours")
        total.void_reason = "The person took it back"
    await books.rebuild(user_id, "voided")


async def noted_totals(user_id: UUID) -> list[NotedTotal]:
    """The totals that hold, the latest month first."""
    async with session() as db:
        totals = await typed.totals(db, user_id)
    if not totals:
        return []
    said = await books.said_of_totals(user_id, totals)
    _, entries = await ledger.journal(user_id, until=date.max)
    accounts = {account.id: account for account in await ledger.accounts(user_id)}
    booked = {entry.id: entry for entry in entries}
    found = []
    for total in totals:
        account_id, used = said[total.id]
        entry = booked.get(books.total_entry_id(total.id))
        unexplained = ZERO
        if entry:
            unexplained = sum(
                (
                    ledger.sign(line, accounts[line.account_id].type) * line.amount
                    for line in entry.lines
                    if line.account_id == account_id
                ),
                ZERO,
            )
        found.append(
            NotedTotal(
                total.id,
                account_id,
                total.first_day,
                total.last_day,
                total.change,
                total.currency,
                used,
                unexplained,
            )
        )
    return sorted(found, key=lambda of: (of.last_day, str(of.id)), reverse=True)


async def _draft_of(db: AsyncSession, user_id: UUID, entry_id: UUID) -> typed.TypedEntry:
    entry = await db.get(typed.TypedEntry, entry_id, with_for_update=True)
    if entry is None or entry.user_id != user_id or not entry.draft:
        raise NotFound("There is no draft of yours with this id")
    return entry


async def post_entry(user_id: UUID, entry_id: UUID) -> None:
    """Take a draft into the books."""
    async with session() as db:
        (await _draft_of(db, user_id, entry_id)).draft = False
    await books.rebuild(user_id, "typed")


async def delete_draft(user_id: UUID, entry_id: UUID) -> None:
    """Take a draft away. What is in the books is voided instead, and stays."""
    async with session() as db:
        await db.delete(await _draft_of(db, user_id, entry_id))
    await books.rebuild(user_id, "typed")


def _paid_from(user_id: UUID, base: str, accounts: dict, cash_id: UUID | None, currency: str) -> ledger.Account:
    """The account that the money of a purchase comes from. None: no money moves, and what was bought was there
    already, against the opening balances."""
    if cash_id is None:
        cash = books.opening_account(user_id, base, currency)
        accounts[cash.id] = cash
        return cash
    cash = accounts[cash_id]
    holds_money = cash.nature in (None, ledger.Nature.BANK, ledger.Nature.CARD)
    if cash.type not in (ledger.AccountType.ASSET, ledger.AccountType.LIABILITY) or not holds_money:
        raise Invalid(f"The account {cash.name} holds no money that could have paid")
    if cash.currency != currency:
        raise Invalid(f"The account {cash.name} is not in {currency}")
    return cash


@dataclass(frozen=True)
class Payment:
    """What the books would make of the payment of a thing that is not kept yet."""

    # "match": a line of a statement paid it; "taken": that line pays something else already; "settled": somebody has
    # said already what that line is; "not_listed": the statements list all the money of that day and no such payment,
    # so it counts nothing until the person answers; "waits": no statement of that day is in yet.
    outcome: str
    row: Row | None = None  # the line, of "match", "taken" and "settled"


async def foresee_payment(user_id: UUID, day: date, amount: Decimal, paid_from: UUID, currency: str) -> Payment:
    """What paying `amount` from this account would lead to, worked out by the same books and kept nowhere."""
    currency = Currency(currency).code
    base = await _base_of(user_id)
    accounts = await _accounts(user_id, paid_from)
    cash = _paid_from(user_id, base, accounts, paid_from, currency)
    into = books.investments_account(user_id, base, currency)  # what was bought is on an account that is no money
    said = (
        typed.HandLine(into.id, ledger.Direction.DEBIT, amount, currency),
        typed.HandLine(cash.id, ledger.Direction.CREDIT, amount, currency),
    )
    note_id = uuid4()
    found = await books.with_note(user_id, typed.Hand(note_id, day, "", base, said), [into, cash])
    of_it = next((event for event in found.events if found.stood_for.get(event.id) == note_id), None)
    if of_it:
        row = of_it.first
        _, said_by = await books.filed_row(user_id, row.id)
        return Payment("settled" if said_by else "match", row)
    same = (cash.id, False, amount)
    taken = next(
        (
            event.first
            for event in found.events
            if (event.first.account_id, event.first.money_in, event.first.amount) == same
            and abs(event.first.on - day) <= NEAR
            and (event.other or event.id in found.stood_for)
        ),
        None,
    )
    if taken:
        return Payment("taken", taken)
    held = any(of.note.entry_id == note_id for of in found.held)
    return Payment("not_listed" if held else "waits")


async def waiting_lines(user_id: UUID) -> list[tuple[UUID, date, UUID, bool, Decimal, str]]:
    """The lines of the typed entries that are not counted until the person answers: the transaction, its day, the
    account, whether it is a debit, the amount and the currency."""
    held = {of.transaction_id for of in await books.waiting(user_id)}
    if not held:
        return []
    async with session() as db:
        hands = await typed.hands(db, user_id)
    return [
        (hand.id, hand.day, line.account_id, line.direction is ledger.Direction.DEBIT, line.amount, line.currency)
        for hand in hands
        if hand.id in held
        for line in hand.lines
    ]


async def add_asset(
    user_id: UUID,
    nature: ledger.Nature,
    name: str,
    currency: str,
    day: date,
    amount: Decimal,
    memo: str,
    paid_from: UUID | None,
    asset_kind: str,
) -> tuple[UUID, UUID]:
    """Keep that a person has a thing from a day, at what it cost: on the account of its name, which is made where
    they have none, against the account that paid or, where nothing was paid, the opening balances. It gives the
    account and the entry."""
    currency = Currency(currency).code
    base = await _base_of(user_id)
    accounts = await _accounts(user_id, paid_from)
    cash = _paid_from(user_id, base, accounts, paid_from, currency)  # before anything is kept
    made = await made_accounts(user_id)
    same = (name.casefold(), currency, ledger.AccountType.ASSET, nature)
    account_id = next(
        (
            of.id
            for of in accounts.values()
            if of.id in made and (of.name.casefold(), of.currency, of.type, of.nature) == same
        ),
        None,
    ) or await create_account(user_id, name, ledger.AccountType.ASSET, currency, nature, None, asset_kind=asset_kind)
    accounts[account_id] = (await _accounts(user_id, account_id))[account_id]
    rate = None if currency == base else await _rate_of(user_id, base, currency, day)
    lines = (
        ledger.Line(account_id, ledger.Direction.DEBIT, amount, currency, rate),
        ledger.Line(cash.id, ledger.Direction.CREDIT, amount, currency, rate),
    )
    entry_id = uuid4()
    await _keep(user_id, [ledger.Entry(entry_id, day, memo, entry_id, base, lines, typed=True)], accounts)
    return account_id, entry_id


async def type_trade(
    user_id: UUID,
    day: date,
    memo: str,
    cash_id: UUID | None,
    into_id: UUID | None,
    amount: Decimal,
    buys: bool,
    currency: str,
) -> UUID:
    """Move the money of a trade that a person typed, on the account that they say paid it or received it; without
    one, what was bought was there already (`_paid_from`). The other side is the account of investments of `into_id`,
    where that is one, else `Investments` of the currency."""
    accounts = await _accounts(user_id, cash_id)
    base = await _base_of(user_id)
    cash = _paid_from(user_id, base, accounts, cash_id, currency)
    into = accounts.get(into_id)
    if into is None or into.nature not in ledger.SECURITIES or into.currency != cash.currency or into == cash:
        into = books.investments_account(user_id, base, cash.currency)
    accounts[into.id] = into
    debit, credit = (into, cash) if buys else (cash, into)
    rate = await _rate_of(user_id, base, cash.currency, day)
    lines = (
        ledger.Line(debit.id, ledger.Direction.DEBIT, amount, cash.currency, rate),
        ledger.Line(credit.id, ledger.Direction.CREDIT, amount, cash.currency, rate),
    )
    entry_id = uuid4()
    await _keep(user_id, [ledger.Entry(entry_id, day, memo, entry_id, base, lines, typed=True)], accounts)
    return entry_id


async def type_move(
    user_id: UUID,
    day: date,
    memo: str,
    account_id: UUID,
    cash_id: UUID | None,
    against: ledger.Account,
    amount: Decimal,
    adds: bool,
) -> UUID:
    """Move money between the account of a thing and the account that paid it or received its money; where none is
    said, `against` stands for it."""
    accounts, base = await _accounts(user_id, account_id, cash_id), await _base_of(user_id)
    thing = accounts[account_id]
    cash = _paid_from(user_id, base, accounts, cash_id, thing.currency) if cash_id else against
    accounts[cash.id] = cash
    debit, credit = (thing, cash) if adds else (cash, thing)
    rate = None if thing.currency == base else await _rate_of(user_id, base, thing.currency, day)
    lines = (
        ledger.Line(debit.id, ledger.Direction.DEBIT, amount, thing.currency, rate),
        ledger.Line(credit.id, ledger.Direction.CREDIT, amount, thing.currency, rate),
    )
    entry_id = uuid4()
    await _keep(user_id, [ledger.Entry(entry_id, day, memo, entry_id, base, lines, typed=True)], accounts)
    return entry_id


async def type_dividend(
    user_id: UUID, day: date, memo: str, cash_id: UUID | None, currency: str, amount: Decimal
) -> UUID:
    """Take in what arrived of a dividend that a person records, on the account that they say received it, else on
    `Brokerage Cash` of the currency. Against it is as much dividend income."""
    accounts, base = await _accounts(user_id, cash_id), await _base_of(user_id)
    cash = accounts[cash_id] if cash_id else books.brokerage_account(user_id, base, currency)
    if cash.type is not ledger.AccountType.ASSET or cash.currency != currency:
        raise Invalid(f"The account that received it is not one of assets in {currency}")
    income = books.dividends_account(user_id, base, currency)
    rate = await _rate_of(user_id, base, currency, day)
    lines = (
        ledger.Line(cash.id, ledger.Direction.DEBIT, amount, currency, rate),
        ledger.Line(income.id, ledger.Direction.CREDIT, amount, currency, rate),
    )
    entry_id = uuid4()
    entry = ledger.Entry(entry_id, day, memo, entry_id, base, lines, typed=True)
    await _keep(user_id, [entry], accounts | {cash.id: cash, income.id: income})
    return entry_id


async def void_entry(user_id: UUID, entry_id: UUID, reason: str) -> None:
    """Take an entry that a person typed out of the books. It stays, with why. One that files say is not voided."""
    async with session() as db:
        entry = await db.get(typed.TypedEntry, entry_id)
        if entry is None or entry.user_id != user_id or entry.draft:
            raise NotFound("There is no entry of yours with this id that you typed")
        if entry.void_reason is None:
            entry.void_reason = reason
    await books.rebuild(user_id, "voided")


async def restore_entry(user_id: UUID, entry_id: UUID) -> None:
    """Take a voided entry into the books again. Of an opening balance, the one that replaced it is voided, so an
    account keeps one."""
    async with session() as db:
        entry = await db.get(typed.TypedEntry, entry_id, with_for_update=True)
        if entry is None or entry.user_id != user_id or entry.draft:
            raise NotFound("There is no entry of yours with this id that you typed")
        entry.void_reason = None
        await db.flush()
        hands = await typed.hands(db, user_id)
        (restored,) = [of for of in hands if of.id == entry_id]
        accounts = {line.account_id for line in restored.lines}
        if accounts & {
            books.opening_account(user_id, entry.base_currency, line.currency).id for line in restored.lines
        }:
            for other in hands:
                if other.id != entry_id and {line.account_id for line in other.lines} == accounts:
                    (await db.get_one(typed.TypedEntry, other.id)).void_reason = "An opening balance was restored"
    await books.rebuild(user_id, "restored")


def _as_entry(of: typed.Hand) -> ledger.Entry:
    lines = tuple(ledger.Line(at.account_id, at.direction, at.amount, at.currency, at.rate) for at in of.lines)
    return ledger.Entry(of.id, of.day, of.memo, of.id, of.base_currency, lines, typed=True)


async def voided(user_id: UUID) -> list[tuple[ledger.Entry, str]]:
    """The voided entries with why, the newest day first."""
    async with session() as db:
        found = await typed.hands(db, user_id, voided=True)
    return [(_as_entry(of), of.void_reason) for of in reversed(found)]


async def drafts(user_id: UUID) -> list[ledger.Entry]:
    """The entries that wait to be posted, the newest day first."""
    async with session() as db:
        found = await typed.hands(db, user_id, drafts=True)
    return [_as_entry(of) for of in reversed(found)]


async def _accounts(user_id: UUID, *ids: UUID | None) -> dict[UUID, ledger.Account]:
    """The accounts of the user. Each id that is given has to be one of them."""
    accounts = {account.id: account for account in await ledger.accounts(user_id)}
    if any(of is not None and of not in accounts for of in ids):
        raise NotFound("There is no such account of yours")
    return accounts


def _fits(kind: ledger.Nature | None, type_: ledger.AccountType) -> None:
    if kind is not None and KINDS.get(kind) is not type_:
        raise Invalid(f"An account of the kind {kind.value} is not an account of the type {type_.value}")


async def made_accounts(user_id: UUID) -> set[UUID]:
    """The accounts that a person made."""
    query = select(typed.AccountWord.account_id).where(typed.AccountWord.user_id == user_id, typed.AccountWord.made)
    async with session() as db:
        return set(await db.scalars(query))


async def asset_kinds(user_id: UUID) -> dict[UUID, str]:
    """By account of a thing that a person added: what they said it is."""
    word = typed.AccountWord
    query = select(word.account_id, word.asset_kind).where(word.user_id == user_id, word.asset_kind.is_not(None))
    async with session() as db:
        return dict((await db.execute(query)).all())


async def guessed_kinds(user_id: UUID) -> set[UUID]:
    """The accounts whose kind only the model has said."""
    word = typed.AccountWord
    query = select(word.account_id).where(
        word.user_id == user_id, word.kind.is_(None), word.suggested_kind.is_not(None)
    )
    async with session() as db:
        return set(await db.scalars(query))


async def create_account(
    user_id: UUID,
    name: str,
    type_: ledger.AccountType,
    currency: str,
    kind: ledger.Nature | None,
    parent_id: UUID | None,
    code: str | None = None,
    description: str | None = None,
    asset_kind: str | None = None,
) -> UUID:
    await _accounts(user_id, parent_id)
    _fits(kind, type_)
    currency = Currency(currency).code
    account_id = uuid4()
    async with session() as db:
        db.add(
            typed.AccountWord(
                user_id=user_id,
                account_id=account_id,
                made=True,
                type=type_.value,
                currency=currency,
                known_as=name,
                kind=None if kind is None else kind.value,
                parent_id=parent_id,
                code=code,
                description=description,
                asset_kind=asset_kind,
            )
        )
    await books.rebuild(user_id, "account")
    return account_id


async def change_account(user_id: UUID, account_id: UUID, changes: dict) -> None:
    """``changes`` of `name`, `code`, `description`, `kind`, `parent_id` and `active`; None takes back what the person
    said."""
    accounts = await _accounts(user_id, account_id, changes.get("parent_id"))
    account = accounts[account_id]
    if "kind" in changes:
        _fits(changes["kind"], account.type)
        changes["kind"] = None if changes["kind"] is None else changes["kind"].value
    above = changes.get("parent_id")
    while above is not None:  # it would be part of itself, and no report could list it
        if above == account_id:
            raise Invalid(f"The account {account.name} cannot be part of itself")
        above = accounts[above].parent_id
    files = await books.files_of_accounts(user_id)
    async with session() as db:
        word = await speak_of(db, user_id, account, files.get(account_id, ()))
        for name, value in changes.items():
            setattr(word, name, value)
    await books.rebuild(user_id, "account")


async def suggest_kinds(user_id: UUID) -> tuple[int, int]:
    """Ask the model what kind the accounts are that nobody knows the kind of, and keep what it says as a suggestion.
    How many were asked about, and how many got one. None is asked about while the person has the classification off.
    The call holds no transaction."""
    async with session() as db:
        if not (await users.settings_of(db, user_id)).ai_classification:
            return 0, 0
    asked = kinds.unknown(await ledger.accounts(user_id))[: kinds.AT_ONCE]
    if not asked:
        return 0, 0
    said = await kinds.ask(asked)
    files = await books.files_of_accounts(user_id)
    async with session() as db:
        for account in asked:
            if account.id in said:
                word = await speak_of(db, user_id, account, files.get(account.id, ()))
                word.suggested_kind = said[account.id].value
    await books.rebuild(user_id, "account kinds")
    return len(asked), len(said)


# The accounts that money lies on or is owed on: those of bank and card statements.
_MERGEABLE = frozenset({ledger.Nature.BANK, ledger.Nature.CARD, None})


async def merge_account(user_id: UUID, account_id: UUID, into_id: UUID) -> None:
    """Say that an account is the same as another one, as a card that was issued anew under another number: the files
    of both are of one account then, under the id of the second, and every transaction on either is on it."""
    if account_id == into_id:
        raise Invalid("An account is not merged into itself")
    accounts = await _accounts(user_id, account_id, into_id)
    one, other = accounts[account_id], accounts[into_id]
    files = await books.files_of_accounts(user_id)
    if not (files.get(account_id) and files.get(into_id)):
        raise Invalid("Only accounts that files are of can be merged")
    if (one.type, one.currency) != (other.type, other.currency) or {one.nature, other.nature} - _MERGEABLE:
        raise Invalid("Only two bank accounts, or two cards, of one currency can be merged")
    await _say_merged(user_id, account_id, str(into_id))


async def unmerge_account(user_id: UUID, account_id: UUID) -> None:
    """Take back that an account was merged into another one."""
    if account_id not in await merged_accounts(user_id):
        raise NotFound("There is no such merged account of yours")
    await _say_merged(user_id, account_id, None)


async def merged_accounts(user_id: UUID) -> dict[UUID, UUID]:
    """By each account that a person merged into another one: into which."""
    return {
        UUID(of.subject.removeprefix("account ")): UUID(of.value)
        for of in await words.holding(user_id)
        if of.aspect is Aspect.MERGED_ACCOUNT
    }


async def _say_merged(user_id: UUID, account_id: UUID, value: str | None) -> None:
    async with session() as db:
        said = [New(f"account {account_id}", Aspect.MERGED_ACCOUNT, value)]
        await words.add(db, user_id, said, by_person=True)
    await books.rebuild(user_id, "account")


async def delete_account(user_id: UUID, account_id: UUID) -> None:
    """Take away an account that a person made and that nothing is on. What is part of it moves up."""
    account = (await _accounts(user_id, account_id))[account_id]
    if account_id not in await made_accounts(user_id):
        raise Conflict(f"The account {account.name} comes from your files or your books, and goes when they do")
    if account_id in await books.files_of_accounts(user_id):
        raise Conflict(f"The account {account.name} has files: say which other account they are of first")
    async with session() as db:
        noted = await typed.totals(db, user_id)
    if any(total.account_id == account_id for total in noted):
        raise Conflict(f"The account {account.name} has a noted total: take it back first")
    _, entries = await ledger.journal(user_id, until=date.max)
    async with session() as db:
        kept = (await typed.load(db, user_id)).entries  # also those that wait, which move nothing yet
    if any(line.account_id == account_id for entry in (*entries, *kept) for line in entry.lines):
        raise Conflict(f"The account {account.name} has entries: void them first")
    if any(line.account_id == account_id for entry in await drafts(user_id) for line in entry.lines):
        raise Conflict(f"The account {account.name} has drafts: delete them first")
    async with session() as db:
        of_user = typed.AccountWord.user_id == user_id
        above = await db.scalar(
            select(typed.AccountWord.parent_id).where(of_user, typed.AccountWord.account_id == account_id)
        )
        await db.execute(
            update(typed.AccountWord).where(of_user, typed.AccountWord.parent_id == account_id).values(parent_id=above)
        )
        await db.execute(delete(typed.AccountWord).where(of_user, typed.AccountWord.account_id == account_id))
    await books.rebuild(user_id, "account")
