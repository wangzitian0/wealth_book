"""Which rows are one event, and which two events are one transfer. All rows of all accounts are read together.

Nothing here changes a row. The answer is a function of the rows and of what each payer is, so one more statement,
or one statement less, gives the same answer in any order of upload. This is the one place that says what is a
transfer: nothing later looks for one again.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Container, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid5

from wealth_book.book.categories import OWN_MOVE, Category

# A bracket with what is in it, up to the first one that closes. One that none closes is taken whole and kept:
# looked for again from each "(" on, a long text takes minutes.
_BRACKETS = re.compile(r"\([^)\n]*\)?")
_PAYER_LENGTH = 200  # a name is the key of what is said of a payer: the database indexes no key of thousands
NAMESPACE = UUID("2b0f6a53-9d3e-4a57-8f0c-7a3f6d1b9c24")
# A card shows a payment on the day it was made and the bank after the weekend, so money can arrive before it left.
EARLIEST, LATEST = -3, 7
# Two amounts in two currencies are one exchange when their values differ by no more than the spread of a bank.
SPREAD = Decimal("0.03")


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

    @property
    def first(self) -> Row:
        return self.rows[0]


@dataclass(frozen=True)
class Word:
    """What somebody said a payer or an event is."""

    category: Category
    by_person: bool = False
    account: str | None = None  # of the category, as a person named it


def payer(text: str) -> str:
    """Who is on the other side, as far as the text says it: the text without dates, references and numbers."""
    plain = _BRACKETS.sub(lambda found: " " if found[0].endswith(")") else found[0], text.upper())
    words = re.sub(r"[#*/:_-]", " ", plain).split()
    return " ".join(word for word in words if not re.search(r"\d{3,}", word))[:_PAYER_LENGTH] or "?"


def speaker(rows: Iterable[Row], payers: Mapping[tuple[str, bool], Word]) -> Row:
    """The row whose wording names the payer of a movement.

    Files word one movement differently. A wording that a person judged counts for all of them, then one that the model
    could judge.
    """

    def rank(row: Row) -> tuple:
        word = payers.get((payer(row.text), row.money_in))
        known = word is not None and word.category is not Category.TO_CONFIRM
        return not (word and word.by_person), not known, payer(row.text)

    return min(rows, key=rank)


def speaks(rows: Iterable[Row], payers: Mapping[tuple[str, bool], Word]) -> Word | None:
    """What the payer of a movement is."""
    row = speaker(rows, payers)
    return payers.get((payer(row.text), row.money_in))


def events_of(rows: Iterable[Row], apart: Container[UUID] = ()) -> list[Event]:
    """Rows of two files that say the same of one account and day are one event. Two in one file are two. In the
    accounts `apart`, where each file is a receipt of one payment, two are one only with the same wording."""
    alike: dict[tuple, dict[UUID, list[Row]]] = defaultdict(lambda: defaultdict(list))
    for row in sorted(rows, key=lambda row: (row.on, str(row.file_id), row.position)):
        alike[(row.account_id, row.currency, row.on, row.money_in, row.amount)][row.file_id].append(row)
    events: list[Event] = []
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
                if free and row.account_id not in apart:
                    free.pop(0).append(row)
                else:
                    found.append([row])
        seen: Counter[str] = Counter()
        for group in found:
            group.sort(key=lambda row: (row.text, str(row.file_id)))  # the same wording speaks in any order of upload
            name = min(payer(row.text) for row in group)
            events.append(Event(uuid5(NAMESPACE, repr((*map(str, key), name, seen[name]))), group))
            seen[name] += 1
    return events


def judge(events: Iterable[Event], payers: Mapping[tuple[str, bool], Word], said: Mapping[UUID, Word]) -> None:
    """What a person said of a row of the event, else what the payer is."""
    for event in events:
        own = next((said[row.id] for row in event.rows if row.id in said), None)
        word = own or speaks(event.rows, payers)
        event.stated = own is not None
        event.category = word.category if word else Category.TO_CONFIRM
        event.account = word.account if word else None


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
