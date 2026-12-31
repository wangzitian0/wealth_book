"""Which rows are one event, and which two events are one transfer. All rows of all accounts are read together.

Nothing here changes a row. The answer is a function of the rows and of what each payer is, so one more statement,
or one statement less, gives the same answer in any order of upload. This is the one place that says what is a
transfer: nothing later looks for one again.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Protocol
from uuid import UUID, uuid5

from wealth_book.book.accounts import Listing
from wealth_book.book.categories import OWN_MOVE, Category
from wealth_book.money import to_money

# A bracket with what is in it, up to the first one that closes. One that none closes is taken whole and kept:
# looked for again from each "(" on, a long text takes minutes.
_BRACKETS = re.compile(r"\([^)\n]*\)?")
_PAYER_LENGTH = 200  # a name is the key of what is said of a payer: the database indexes no key of thousands
# A month, or a month with its year, as a statement prints the period that a payment is for.
_MONTH = re.compile(
    r"(JAN(UARY)?|FEB(RUARY)?|MAR(CH)?|APR(IL)?|MAY|JUNE?|JULY?|AUG(UST)?|SEP(T(EMBER)?)?|OCT(OBER)?|NOV(EMBER)?|"
    r"DEC(EMBER)?)('?\d\d)?"
)
NAMESPACE = UUID("2b0f6a53-9d3e-4a57-8f0c-7a3f6d1b9c24")
# A card shows a payment on the day it was made and the bank after the weekend, so money can arrive before it left.
EARLIEST, LATEST = -3, 7
# Two amounts in two currencies are one exchange when their values differ by no more than the spread of a bank. A
# transfer in one currency can arrive short by as much: the fee.
SPREAD = Decimal("0.03")
# A reference or order number, as a bank prints it with a movement, has at least so many digits.
_REFERENCE_DIGITS = 8


@dataclass(frozen=True)
class Row:
    """One line of one file that says a day, a direction and an amount."""

    id: UUID
    file_id: UUID
    reading_account_id: UUID
    on: date
    money_in: bool
    amount: Decimal
    currency: str
    text: str
    position: int
    account_id: UUID | None = None  # the own account, once it is known
    # What a picture in the file says of the row: who is on the other side, what it was for, and both in words.
    party: str = ""
    memo: str = ""
    picture: str = ""
    # What a person said of the row itself.
    void: bool = False  # it is not real: it moved nothing
    alone: bool = False  # it is a movement of its own, whatever else says the same
    split: "tuple[Part, ...]" = ()  # what its money went to, over several categories
    joins: str = ""  # what another movement is kept under: a person put this one into its transaction
    cash: UUID | None = None  # the cash account of the person that the money went to, as they said

    @property
    def month_only(self) -> bool:
        return False  # a file says the day


@dataclass(frozen=True)
class Part:
    """One share of a movement that a person split."""

    category: Category
    amount: Decimal
    account: str | None = None  # of the category, as the person named it


@dataclass
class Event:
    """One movement of money on one own account. Two statements that both list it have a row of it each."""

    id: UUID
    rows: list[Row]
    category: Category = Category.TO_CONFIRM
    account: str | None = None  # the account that a person named for it, apart from that of the category
    stated: bool = False  # a person said what this one is
    other: "Event | None" = field(default=None, repr=False)  # the same money on another own account
    exchanged: bool = False  # the two sides are in two currencies
    told: bool = False  # a person said that rows of two files, which differ, are this one payment

    @property
    def first(self) -> Row:
        return self.rows[0]

    @property
    def void(self) -> bool:
        """Every row of it was struck out: it is in no report, and is still there to be taken back."""
        return all(row.void for row in self.rows)

    @property
    def alone(self) -> bool:
        return any(row.alone for row in self.rows)

    @property
    def split(self) -> tuple[Part, ...]:
        return next((row.split for row in self.rows if row.split), ())

    @property
    def joins(self) -> str:
        return next((row.joins for row in self.rows if row.joins), "")


@dataclass(frozen=True)
class Word:
    """What somebody said a payer or an event is."""

    category: Category
    by_person: bool = False
    account: str | None = None  # of the category, as a person named it
    reason: str = ""  # of the model: the few words in which it said why


# A record beside the statements may say another day than the statement: a card books late.
NEAR = timedelta(days=3)


def payer(text: str) -> str:
    """Who is on the other side, as far as the text says it: the text without dates, references and numbers, and
    without the months that end it. A month further inside, or right after TO or FROM, may be part of a name."""
    plain = _BRACKETS.sub(lambda found: " " if found[0].endswith(")") else found[0], text.upper())
    words = [word for word in re.sub(r"[#*/:_-]", " ", plain).split() if not re.search(r"\d{3,}", word)]
    while len(words) > 1 and _MONTH.fullmatch(words[-1]) and words[-2] not in ("TO", "FROM"):
        words.pop()
    return " ".join(words)[:_PAYER_LENGTH] or "?"


@dataclass(frozen=True)
class TypedMove:
    """What one line of an entry that a person typed moves on an account."""

    entry_id: UUID
    on: date
    account_id: UUID
    money_in: bool  # a debit
    amount: Decimal
    currency: str
    opening: bool  # True: of an opening balance, which is what the account held at the start of that day
    line: int = 0  # the place of the line in its entry
    month_only: bool = False  # the person knows the month alone: `on` is its last day


def _near(record: "Record", day: date, within: timedelta = NEAR) -> bool:
    """Whether a line of that day can be what the record says. A record of a month alone is near every day of it."""
    if record.month_only:
        return (day.year, day.month) == (record.on.year, record.on.month)
    return abs(day - record.on) <= within


def payer_of(row: Row) -> str:
    """Who is on the other side: whom a picture of the file names for the row, else as far as the text says it."""
    return payer(row.party or row.memo or row.text)


def word_on(row: Row, payers: Mapping[tuple[str, bool], Word]) -> Word | None:
    """What the payer of a row is, when its text and a picture of it may name two.

    A person's word wins, on the pictured payer first. Else the picture, which says more than the printed line. A picture
    that the model could not judge takes no category away.
    """
    printed = payers.get((payer(row.text), row.money_in))
    pictured = payers.get((payer_of(row), row.money_in)) if row.picture else None
    ranked = (
        pictured if pictured and pictured.by_person else None,
        printed if printed and printed.by_person else None,
        pictured if pictured and pictured.category is not Category.TO_CONFIRM else None,
        printed,
        pictured,
    )
    return next((word for word in ranked if word), None)


def speaker(rows: Iterable[Row], payers: Mapping[tuple[str, bool], Word]) -> Row:
    """The row whose wording names the payer of a movement.

    Files word one movement differently. A wording that a person judged counts for all of them, then one that the model
    could judge, then one that a picture says more of.
    """

    def rank(row: Row) -> tuple:
        word = word_on(row, payers)
        known = word is not None and word.category is not Category.TO_CONFIRM
        return not (word and word.by_person), not known, not row.picture, payer(row.text)

    return min(rows, key=rank)


def speaks(rows: Iterable[Row], payers: Mapping[tuple[str, bool], Word]) -> Word | None:
    """What the payer of a movement is."""
    return word_on(speaker(rows, payers), payers)


class Record(Protocol):
    """What a record beside the statements says of one movement: a receipt, a line that a person typed."""

    on: date
    account_id: UUID | None  # None: it names none
    money_in: bool
    amount: Decimal
    currency: str
    month_only: bool


def stood_for[Of: Record](
    events: Iterable[Event], records: Sequence[Of], refused: Callable[[Of, Event], bool] = lambda record, event: False
) -> list[tuple[Event, Of]]:
    """The movements that records beside the statements stand for, so that each is counted once: the same account
    where the record names one, the same currency, way and amount, and days within `NEAR`, as a card books late. The
    nearest day first, and one record for one movement at most. `refused`: a person said that the two are not one."""
    alike: defaultdict[tuple, list[Event]] = defaultdict(list)
    for event in events:
        if not event.void:
            alike[(event.first.currency, event.first.money_in, event.first.amount)].append(event)
    near = [
        ((abs(event.first.on - record.on), event.first.on, str(event.id), place), event, place)
        for place, record in enumerate(records)
        for event in alike.get((record.currency, record.money_in, record.amount), ())
        if record.account_id in (None, event.first.account_id)
        and _near(record, event.first.on)
        and not refused(record, event)
    ]
    free, taken, found = dict(enumerate(records)), set(), []
    for _, event, place in sorted(near, key=lambda each: each[0]):
        if event.id not in taken and place in free:
            taken.add(event.id)
            found.append((event, free.pop(place)))
    return found


def signed(of: Row | TypedMove) -> Decimal:
    """What a movement adds to its account."""
    return of.amount if of.money_in else -of.amount


def left_open(
    listing: Listing,
    printed: Iterable[Listing],
    events: Iterable[Event],
    typed: Iterable[TypedMove] = (),
    amounts: Mapping[UUID, Decimal] = {},
) -> Decimal:
    """What the rows of these days leave open between the two balances that a file prints.

    Another file of the same account and days, such as a CSV beside its PDF, adds its rows. `typed` is what a person
    typed that no row is of: money that moved too. `amounts`: what an event that was read wrong moved in truth.
    """
    balance = listing.printed
    of_the_days = {of.file_id for of in printed if (of.printed.start, of.printed.end) == (balance.start, balance.end)}
    moved = sum(
        amounts.get(event.id, signed(event.first))
        for event in events
        if not event.void and any(row.file_id in of_the_days for row in event.rows)
    )
    moved += sum(signed(of) for of in typed if balance.start < of.on <= balance.end)
    return to_money(balance.closing - balance.opening - moved)


def read_wrong(
    events: Sequence[Event],
    records: Sequence[TypedMove],
    accounts: Mapping[UUID, Sequence[Listing]],
    right: set[UUID],
    refused: Callable[[TypedMove, Event], bool] = lambda record, event: False,
) -> list[tuple[Event, TypedMove]]:
    """The movements that were read wrong and that a person typed right: the typed line stands for the row.

    The owner's rule: where the model misread a row and a person typed the same, the person is trusted. The line is of
    the same account and currency and at most `NEAR` away, and it differs from the row by exactly what a file of the
    row leaves open between its two printed balances. `right`: the events that a line of their own amount stands for.
    """
    free, amounts, found = list(records), {}, []
    for account_id, listings in accounts.items():
        printed = [of for of in listings if of.printed]
        own = sorted(
            (event for event in events if event.first.account_id == account_id and not event.void),
            key=lambda event: (event.first.on, str(event.id)),
        )
        for listing in sorted(printed, key=lambda of: (of.printed.end, of.printed.start, of.order)):
            if not (short := left_open(listing, printed, own, amounts=amounts)):
                continue
            near = [
                ((abs(event.first.on - record.on), event.first.on, str(event.id), str(record.entry_id)), event, record)
                for event in own
                if event.id not in right
                and event.id not in amounts
                and any(row.file_id == listing.file_id for row in event.rows)
                for record in free
                if record.account_id == account_id
                and record.currency == event.first.currency
                and _near(record, event.first.on)
                and signed(record) == signed(event.first) + short
                and not refused(record, event)
            ]
            if near:
                _, event, record = min(near, key=lambda each: each[0])
                amounts[event.id] = signed(record)
                free.remove(record)
                found.append((event, record))
    return found


# What a note may be a line of: a line of its account within the month, nearly of its amount or near its day.
ALIKE_DAYS, ALIKE_SHARE = timedelta(days=31), Decimal("0.05")
_WITHDRAWN = frozenset({Category.CASH_WITHDRAWAL})


@dataclass(frozen=True)
class Held:
    """A note of money that no line stands for and that is not counted until a person answers."""

    note: TypedMove
    # "covered": a statement prints the balances of the day, so its lines are all the money of that day.
    # "alike": a line of a file without balances looks like it.
    # "several": it can be one of several lines of its account.
    # "elsewhere": a line of another account looks like it.
    # "account": a receipt of which nobody has said the account.
    why: str
    row_id: UUID | None  # the line that it may be
    receipt: bool = False  # it is a receipt, not something that a person typed


def held(
    notes: Sequence[TypedMove],
    events: Sequence[Event],
    accounts: Mapping[UUID, Sequence[Listing]],
    refused: Callable[[TypedMove, Event], bool],
    amounts: Mapping[UUID, Decimal],
    taken: Collection[UUID] = (),
    own_payment: Collection[UUID] = (),
) -> list[Held]:
    """The notes that no line stands for and that are not money of their own. `taken`: the events that a note stands
    for already, which no other note may be. `own_payment`: those that a person said are another payment than any
    that looks like them."""
    own: defaultdict[UUID, list[Event]] = defaultdict(list)
    for event in events:
        if not event.void:
            own[event.first.account_id].append(event)
    of_account: defaultdict[UUID, list[TypedMove]] = defaultdict(list)
    for note in notes:
        of_account[note.account_id].append(note)
    found = []
    for account_id, group in of_account.items():
        listings = accounts.get(account_id, ())
        printed = [of for of in listings if of.printed]
        bare = {of.file_id for of in listings if not of.printed}
        lines = own[account_id]
        reconciled, filling = set[tuple](), set[tuple]()  # the days that reconcile, and the notes that fill a gap
        between = set[tuple]()  # the notes that are money which moved between two statements
        for listing in printed:
            days = (listing.printed.start, listing.printed.end)
            gap = left_open(listing, printed, lines, amounts=amounts)
            if not gap:
                reconciled.add((listing.currency, *days))
            else:
                filling |= _fill(gap, group, listing.currency, *days)
            earlier = [of for of in printed if of.currency == listing.currency and of.printed.end < days[0]]
            if earlier:
                last = max(earlier, key=lambda of: of.printed.end).printed
                # The list of what is open shows the difference on the first day of the later statement.
                if moved := to_money(listing.printed.opening - last.closing):
                    between |= _fill(moved, group, listing.currency, last.end + timedelta(days=1), days[0])
        for note in group:
            if (note.entry_id, note.line) in between:
                continue
            covered = _covering(note, printed)
            may_be = [
                event
                for event in lines
                if event.id not in taken
                and (event.first.currency, event.first.money_in) == (note.currency, note.money_in)
                and _near(note, event.first.on, ALIKE_DAYS)
                and not refused(note, event)
                and (
                    abs(event.first.amount - note.amount) <= ALIKE_SHARE * note.amount
                    and _near(note, event.first.on)
                    or event.first.amount == note.amount
                )
            ]
            nearest = min(
                may_be,
                key=lambda event: (abs(event.first.amount - note.amount), abs(event.first.on - note.on), str(event.id)),
                default=None,
            )
            row_id = nearest.first.id if nearest else None
            if covered:
                if reconciled.intersection(covered) or (note.entry_id, note.line) not in filling:
                    found.append(Held(note, "covered", row_id))
            elif nearest and note.entry_id not in own_payment and any(row.file_id in bare for row in nearest.rows):
                found.append(Held(note, "alike", row_id))
    return found


def may_be(record: TypedMove, events: Iterable[Event], refused: Callable[[TypedMove, Event], bool]) -> list[Event]:
    """The lines that a record which the rules leave uncertain can be asked about: of its currency and way, within
    `ALIKE_DAYS`, the nearest in amount and then in day first. Of another account, money between own ones is none."""
    found = [
        event
        for event in events
        if not event.void
        and (event.first.currency, event.first.money_in) == (record.currency, record.money_in)
        and _near(record, event.first.on, ALIKE_DAYS)
        and (event.first.account_id == record.account_id or event.category not in OWN_MOVE | _WITHDRAWN)
        and not refused(record, event)
    ]
    return sorted(
        found,
        key=lambda event: (abs(event.first.amount - record.amount), abs(event.first.on - record.on), str(event.id)),
    )


def move_of(event: Event) -> TypedMove:
    """A receipt that no line stands for, as what a note of it would say."""
    of = event.first
    return TypedMove(event.id, of.on, of.account_id, of.money_in, of.amount, of.currency, False)


def _could_be(note: TypedMove, events: Sequence[Event], refused: Callable[[TypedMove, Event], bool]) -> Event | None:
    """Of the lines that a note can be, the nearest that nobody has said it is not."""
    left = (event for event in events if not refused(note, event))
    return min(left, key=lambda event: (abs(event.first.on - note.on), event.first.on, str(event.id)), default=None)


def of_several(
    events: Sequence[Event], notes: Sequence[TypedMove], refused: Callable[[TypedMove, Event], bool]
) -> list[Held]:
    """The notes that could be one of several lines of their account, where the lines are more than the notes. Which
    one, a person says: none is taken without asking. Lines of one day and payer are alike, and any of them will do."""
    could = [
        (
            note,
            [
                event
                for event in events
                if not event.void
                and (event.first.account_id, event.first.currency) == (note.account_id, note.currency)
                and (event.first.money_in, event.first.amount) == (note.money_in, note.amount)
                and _near(note, event.first.on)
            ],
        )
        for note in notes
    ]
    found = []
    for note, lines in could:
        ids = {event.id for event in lines}
        rivals = sum(any(event.id in ids for event in others) for _, others in could)
        unlike = len({(event.first.on, payer_of(event.first)) for event in lines}) > 1
        if unlike and len(lines) > rivals and (nearest := _could_be(note, lines, refused)):
            found.append(Held(note, "several", nearest.first.id))
    return found


def or_elsewhere(
    waiting: Sequence[Held],
    notes: Sequence[TypedMove],
    money: Collection[UUID],
    events: Sequence[Event],
    refused: Callable[[TypedMove, Event], bool],
) -> list[Held]:
    """`waiting`, and of `notes`, which no line stands for, those on `money` that a line of another account looks like.
    Such a line is what the person is asked about, unless one of the note's own account already is."""
    found = {(of.note.entry_id, of.note.line): of for of in waiting}
    moved = OWN_MOVE | _WITHDRAWN  # money between own accounts is no payment that was noted
    on_accounts = {(note.entry_id, note.account_id) for note in notes}
    for note in notes:
        already = found.get((note.entry_id, note.line))
        if note.account_id not in money or already and already.row_id:
            continue
        lines = [
            event
            for event in events
            if not event.void
            and event.category not in moved
            and (note.entry_id, event.first.account_id) not in on_accounts
            and (event.first.currency, event.first.money_in) == (note.currency, note.money_in)
            and event.first.amount == note.amount
            and _near(note, event.first.on)
        ]
        if nearest := _could_be(note, lines, refused):
            found[note.entry_id, note.line] = Held(note, "elsewhere", nearest.first.id)
    return list(found.values())


def _covering(note: TypedMove, printed: Sequence[Listing]) -> list[tuple[str, date, date]]:
    """The printed days that say all the money of the note's day. Of a note of a month alone: none, unless together
    they hold every day of the month."""
    days = [(of.currency, of.printed.start, of.printed.end) for of in printed if of.currency == note.currency]
    if not note.month_only:
        return [of for of in days if of[1] <= note.on <= of[2]]
    day, inside = note.on.replace(day=1), []
    while day <= note.on:
        holding = [of for of in days if of[1] <= day <= of[2]]
        if not holding:
            return []
        furthest = max(holding, key=lambda of: of[2])
        inside.append(furthest)
        day = furthest[2] + timedelta(days=1)
    return inside


def _fill(gap: Decimal, notes: Sequence[TypedMove], currency: str, first: date, last: date) -> set[tuple[UUID, int]]:
    """The notes of these days that fill a gap exactly: one of them, else all of them together."""
    inside = sorted(
        (of for of in notes if of.currency == currency and first <= of.on <= last),
        key=lambda of: (of.on, str(of.entry_id), of.line),
    )
    if one := next((of for of in inside if signed(of) == gap), None):
        return {(one.entry_id, one.line)}
    return {(of.entry_id, of.line) for of in inside} if inside and sum(map(signed, inside)) == gap else set()


# How long after cash was taken out a note of what it paid is taken out of it.
SPENT_WITHIN = timedelta(days=31)


def from_withdrawals(
    notes: Sequence[TypedMove], events: Sequence[Event], refused: Callable[[TypedMove, Event], bool]
) -> dict[tuple[UUID, int], tuple[Decimal, list[Event]]]:
    """What of each note of cash spending is money that was taken out before, which is not spent twice: by the entry and
    line of the note, the amount and the withdrawals that it is of. The latest withdrawal before the note gives first,
    then the one before it."""
    taken_out = sorted(
        (
            event
            for event in events
            if event.category is Category.CASH_WITHDRAWAL
            and not (event.void or event.split or event.first.money_in or event.other)
        ),
        key=lambda event: (event.first.on, str(event.id)),
        reverse=True,
    )
    left = {event.id: event.first.amount for event in taken_out}
    found = {}
    for note in sorted(notes, key=lambda of: (of.on, str(of.entry_id), of.line)):
        need, of_these = note.amount, []
        for event in taken_out:
            if (
                need
                and left[event.id]
                and event.first.currency == note.currency
                and timedelta(0) <= note.on - event.first.on <= SPENT_WITHIN
                and not refused(note, event)
            ):
                part = min(need, left[event.id])
                left[event.id] -= part
                need -= part
                of_these.append(event)
        if of_these:
            found[note.entry_id, note.line] = (note.amount - need, of_these)
    return found


def _of_other_days(a: Row, b: Row, periods: Mapping[UUID, tuple[date, date]]) -> bool:
    """Whether the printed balances of the files of two rows are of days apart: each lists all the money of its days."""
    one, other = periods.get(a.reading_account_id), periods.get(b.reading_account_id)
    return one is not None and other is not None and (one[1] < other[0] or other[1] < one[0])


def _by_reference(
    groups: Sequence[tuple[tuple, list[Row]]], periods: Mapping[UUID, tuple[date, date]]
) -> list[tuple[tuple, list[Row]]]:
    """Two files can date one movement apart. A long number that only the rows of one movement bear is its reference: at
    most one row of a file, all of one amount and way, at most `NEAR` apart. A number that other rows bear too is of a
    shop or an account. What bears one reference is one movement."""
    bearing: defaultdict[tuple[UUID, str], list[Row]] = defaultdict(list)
    for _, group in groups:
        for row in group:
            for word in set(re.findall(r"[A-Z0-9]+", row.text.upper())):
                if sum(map(str.isdigit, word)) >= _REFERENCE_DIGITS:
                    bearing[row.account_id, word].append(row)
    of_row = {row.id: group for _, group in groups for row in group}
    for _, rows in sorted(bearing.items(), key=lambda each: (each[0][1], str(each[0][0]))):
        if (
            len({row.file_id for row in rows}) != len(rows)
            or len({(row.currency, row.money_in, row.amount) for row in rows}) > 1
            or max(row.on for row in rows) - min(row.on for row in rows) > NEAR
        ):
            continue
        first, *rest = sorted(rows, key=lambda row: (row.on, str(row.file_id)))
        into = of_row[first.id]
        for row in rest:
            group = of_row[row.id]
            if (
                group is not into
                and {of.file_id for of in into}.isdisjoint(of.file_id for of in group)
                and not any(_of_other_days(one, other, periods) for one in into for other in group)
            ):
                into.extend(group)
                of_row.update((of.id, into) for of in group)
                group.clear()
    return [(key, group) for key, group in groups if group]


def events_of(
    rows: Iterable[Row],
    receipts: Mapping[UUID, UUID | None] | None = None,
    periods: Mapping[UUID, tuple[date, date]] = {},  # by the reading of an account: the days of its printed balances
) -> list[Event]:
    """Rows of two files that say the same of one account and day are one event, and so are two that bear one reference
    number (`_by_reference`). Two in one file are two. Of rows of different days, the day is that of a reading which
    prints balances (``periods``), else the first.

    ``receipts``: the rows that are of a receipt, each with the account that a person said paid it. A receipt stands
    for a movement that a statement lists (`stood_for`), and its row is one more of that event; else it is an event of
    its own.
    """
    receipts = receipts or {}
    rows = sorted(rows, key=lambda row: (row.on, str(row.file_id), row.position))
    alike: dict[tuple, dict[UUID, list[Row]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row.id not in receipts and not row.alone:
            alike[_alike(row)][row.file_id].append(row)
    events: list[Event] = []
    seen: Counter[tuple] = Counter()

    def add(key: tuple, group: list[Row]) -> None:
        # The same wording speaks in any order of upload, and a struck-out row speaks only where nothing else is left.
        dated_apart = len({row.on for row in group}) > 1

        def order(row: Row) -> tuple:
            day = (row.reading_account_id not in periods, row.on) if dated_apart else ()
            return row.void, day, row.text, str(row.file_id)

        group.sort(key=order)
        name = min(payer(row.text) for row in group)
        events.append(Event(uuid5(NAMESPACE, repr((*map(str, key), name, seen[(key, name)]))), group))
        seen[(key, name)] += 1

    groups: list[tuple[tuple, list[Row]]] = []
    for key, by_file in alike.items():
        found: list[list[Row]] = []
        for listed in by_file.values():
            free, late = list(found), []
            for row in listed:
                same = next((group for group in free if payer(group[0].text) == payer(row.text)), None)
                if same is None:
                    late.append(row)
                else:
                    same.append(row)
                    free = [group for group in free if group is not same]
            for row in late:
                if free:
                    free.pop(0).append(row)
                else:
                    found.append([row])
        groups += [(key, group) for group in found]
    for key, group in _by_reference(groups, periods):
        add(key, group)

    for row in rows:
        if row.alone and row.id not in receipts:
            add(_alike(row), [row])

    beside = sorted((row for row in rows if row.id in receipts), key=lambda row: (row.on, row.text, str(row.file_id)))
    paid = stood_for(events, [replace(row, account_id=receipts[row.id]) for row in beside if not row.alone])
    for event, row in paid:
        event.rows.append(replace(row, account_id=event.first.account_id))
    stands = {row.id for _, row in paid}
    for row in beside:
        if row.id not in stands:
            add(_alike(row), [row])
    return events


def _alike(row: Row) -> tuple:
    """What two files say the same of."""
    return row.account_id, row.currency, row.on, row.money_in, row.amount


# Two files can give one payment another day, or an amount that differs by a little: a payment booked late, a fee that
# one of them adds. Such a pair is never joined by a rule, as two payments can be just as alike: the model judges it,
# else a person says.
Periods = Mapping[UUID, tuple[date, date]]  # by the reading of an account: the days of its printed balances
Said = Mapping[frozenset[str], bool]  # by what two rows are kept under: a person said they are one payment, or two


def twin_subject(one: str, other: str) -> str:
    """What a person's word on whether two rows are one payment is kept under."""
    return "same " + "\n".join(sorted((one, other)))


def _named(event: Event, subjects: Mapping[UUID, str]) -> str:
    return min(subjects[row.id] for row in event.rows)


def _pairs(one: Iterable[Event], other: Iterable[Event], subjects: Mapping[UUID, str]) -> list[tuple[str, str]]:
    ours = [subjects[row.id] for event in one for row in event.rows]
    return [(a, subjects[row.id]) for event in other for row in event.rows for a in ours]


def _strength(event: Event, periods: Periods) -> tuple:
    """Which of two readings of a payment says its day and amount: a statement that prints its balances, else the
    earlier day. The same in any order of upload."""
    first = event.first
    return first.reading_account_id not in periods, first.on, first.amount, first.text, str(first.file_id)


def twins(
    events: Iterable[Event], subjects: Mapping[UUID, str], of_receipt: Collection[UUID], periods: Periods, said: Said
) -> list[tuple[Event, list[Event]]]:
    """The movements of different files of one account that may be one payment, though their days or amounts differ:
    at most `NEAR` and `ALIKE_SHARE` apart, and no file lists both. Each pair is given once, under the one of the two
    whose name comes first. Not those that a person said are two."""
    alike: defaultdict[tuple, list[Event]] = defaultdict(list)
    for event in events:
        if not (event.void or event.alone) and all(row.reading_account_id not in of_receipt for row in event.rows):
            alike[(event.first.account_id, event.first.currency, event.first.money_in)].append(event)
    found: defaultdict[str, list[tuple[tuple, Event]]] = defaultdict(list)
    records: dict[str, Event] = {}
    for group in alike.values():
        files = {event.id: frozenset(row.file_id for row in event.rows) for event in group}
        if len(frozenset().union(*files.values())) < 2:  # thousands of rows of one file are pairs of nothing
            continue
        group.sort(key=lambda event: (event.first.on, _named(event, subjects)))
        for at, one in enumerate(group):
            for after in range(at + 1, len(group)):
                other = group[after]
                days = other.first.on - one.first.on
                if days > NEAR:
                    break
                apart = abs(one.first.amount - other.first.amount)
                if apart > ALIKE_SHARE * max(one.first.amount, other.first.amount):
                    continue
                if files[one.id] & files[other.id]:
                    continue
                if any(_of_other_days(a, b, periods) for a in one.rows for b in other.rows):
                    continue
                if any(said.get(frozenset(pair)) is False for pair in _pairs([one], [other], subjects)):
                    continue
                record, line = sorted((one, other), key=lambda event: _named(event, subjects))
                name = _named(record, subjects)
                records[name] = record
                found[name].append(((apart, days, _named(line, subjects)), line))
    return [
        (records[name], [line for _, line in sorted(found[name], key=lambda each: each[0])]) for name in sorted(found)
    ]


def one_payment(
    events: Sequence[Event],
    subjects: Mapping[UUID, str],
    of_receipt: Collection[UUID],
    periods: Periods,
    judged: Mapping[tuple[str, str], str],  # by what two rows are kept under: the model is sure they are one, and why
    said: Said,
) -> tuple[list[Event], dict[UUID, str]]:
    """The events with those that are one payment put together: what a person said first, then what the model is sure
    of, the nearest first. The model never puts two rows of one file into one. With them, why the model did."""
    part: dict[UUID, list[Event]] = {event.id: [event] for event in events}
    told, why = set[UUID](), {}

    def join(one: Event, other: Event, by_model: bool) -> bool:
        ours, theirs = part[one.id], part[other.id]
        files = [{row.file_id for event in group for row in event.rows} for group in (ours, theirs)]
        refused = any(said.get(frozenset(pair)) is False for pair in _pairs(ours, theirs, subjects))
        if ours is theirs or by_model and (files[0] & files[1] or refused):
            return False
        ours.extend(theirs)
        part.update((event.id, ours) for event in theirs)
        return True

    of_subject = {subjects[row.id]: event for event in events for row in event.rows}
    for key, same in sorted(said.items(), key=lambda each: sorted(each[0])):
        found = [of_subject[subject] for subject in sorted(key) if subject in of_subject]
        if same and len(found) == 2 and not any(event.void for event in found):
            one, other = found
            way = [(of.first.account_id, of.first.currency, of.first.money_in) for of in found]
            if way[0] == way[1] and join(one, other, False):
                told.add(one.id)
    sure = []
    for record, lines in twins(events, subjects, of_receipt, periods, said):
        for line in lines:
            pairs = _pairs([record], [line], subjects)
            reason = next((judged[key] for a, b in pairs for key in ((a, b), (b, a)) if key in judged), None)
            if reason is not None:
                days, apart = abs(line.first.on - record.first.on), abs(line.first.amount - record.first.amount)
                sure.append(((days, apart, _named(record, subjects), _named(line, subjects)), record, line, reason))
    modelled = [(record, reason) for _, record, line, reason in sorted(sure, key=lambda each: each[0])
                if join(record, line, True)]  # fmt: skip
    whole = []
    for event in events:
        group = part[event.id]
        if len(group) == 1:
            whole.append(event)
        elif event is min(group, key=lambda of: _strength(of, periods)):
            rest = sorted((of for of in group if of is not event), key=lambda of: _strength(of, periods))
            rows = [row for of in (event, *rest) for row in of.rows]
            whole.append(replace(event, rows=rows, told=any(of.id in told for of in group)))
            why.update((event.id, reason) for record, reason in modelled if part[record.id] is group)
    return whole, why


def judge(events: Iterable[Event], payers: Mapping[tuple[str, bool], Word], said: Mapping[UUID, Word]) -> None:
    """What a person said of a row of the event, else what the payer is."""
    for event in events:
        own = next((said[row.id] for row in event.rows if row.id in said), None)
        word = own or speaks(event.rows, payers)
        event.stated = own is not None or bool(event.split) or bool(event.first.cash)
        event.category = word.category if word else Category.TO_CONFIRM
        event.account = word.account if word else None
        if event.split:  # what the person split it over says what it is
            event.category, event.account = event.split[0].category, event.split[0].account


def _likeness(event: Event) -> int:
    """How much the event itself speaks for a transfer: it says so, it says nothing, or it names someone else."""
    if event.category in OWN_MOVE:
        return 2
    if event.category in (Category.TO_CONFIRM, Category.LOAN_PRINCIPAL, Category.INVESTMENT_TRADE):
        return -9 if event.stated else 1
    return -9 if event.stated else 0


def pair_transfers(events: Sequence[Event], value: Callable[[Event], Decimal | None]) -> None:
    """Join what left one own account with what reached another. The closest in time first.

    One of the two sides says that it is a transfer, or neither says anything else. ``value`` is the amount in the
    base currency, or `None` where no rate is stored: an exchange joins two amounts of about one value, and one of its
    sides has to say it.
    """
    events = [event for event in events if not (event.void or event.alone or event.split or event.first.cash)]
    sent = [event for event in events if not event.first.money_in]
    received: dict[object, list[Event]] = defaultdict(list)
    for event in events:
        if event.first.money_in:
            received[(event.first.currency, event.first.amount)].append(event)
            received[event.first.on].append(event)

    def join(candidates: Iterable[tuple[Event, Event]], needed: int, exchanged: bool) -> None:
        near = []
        for out, back in candidates:
            days = (back.first.on - out.first.on).days
            likeness = _likeness(out) + _likeness(back)
            if likeness >= needed and out.first.account_id != back.first.account_id and EARLIEST <= days <= LATEST:
                near.append(((-likeness, abs(days), days < 0, out.first.on, str(out.id), str(back.id)), out, back))
        for _, out, back in sorted(near, key=lambda each: each[0]):
            if out.other is None and back.other is None:
                out.other, back.other = back, out
                out.exchanged = back.exchanged = exchanged

    def one_value(out: Event, back: Event) -> bool:
        sent_value, received_value = value(out), value(back)
        if sent_value is None or received_value is None:
            return False
        return abs(sent_value - received_value) <= SPREAD * max(sent_value, received_value)

    join(
        ((out, back) for out in sent for back in received[(out.first.currency, out.first.amount)]),
        needed=2,
        exchanged=False,
    )
    says_so = [event for event in sent if event.other is None and _likeness(event) > 0]
    # One currency, and a little less arrived than left: a fee was taken on the way.
    join(
        (
            (out, back)
            for out in says_so
            for days in range(EARLIEST, LATEST + 1)
            for back in received[out.first.on + timedelta(days=days)]
            if back.other is None
            and back.first.currency == out.first.currency
            and 0 < out.first.amount - back.first.amount <= SPREAD * out.first.amount
        ),
        needed=3,
        exchanged=False,
    )
    join(
        (
            (out, back)
            for out in says_so
            for days in range(EARLIEST, LATEST + 1)
            for back in received[out.first.on + timedelta(days=days)]
            if back.other is None and back.first.currency != out.first.currency and one_value(out, back)
        ),
        needed=3,
        exchanged=True,
    )
