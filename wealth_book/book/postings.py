"""The entries of the books: one for each event, one for the two sides of a transfer, and those for the balances that
the files print and the rows do not explain. Each says what it rests on, by which `ledger` knows it again.
"""

from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid5

from wealth_book.book.accounts import Listing, names
from wealth_book.book.categories import CATEGORIES, OWN_MOVE, Category
from wealth_book.book.resolution import EARLIEST, LATEST, NAMESPACE, Event, TypedMove, left_open, signed
from wealth_book.ledger import Direction, Evidence
from wealth_book.money import to_money

# What money is that went to a broker or came back from it.
_WITH_A_BROKER = frozenset({Category.TRANSFER, Category.INVESTMENT_TRADE})
# A transfer can wait so long for its other side: the next monthly statement of another account shows it.
WAITS = timedelta(days=45)


class Side(StrEnum):
    """The other side of an entry where it is not a category."""

    IN_TRANSIT = "in transit"
    # An own account that has no statements here.
    OUTSIDE = "outside"
    # A card that has no statements here: its debt was never in the books, so paying its bill is spending.
    CARD_BILL = "card bill"
    OPENING = "opening balance"
    # What no file covers: money that moved between the last balance of one and the first of the next.
    UNEXPLAINED = "unexplained"
    # What the rows of a file leave open between the two balances that it prints.
    ON_STATEMENT = "unexplained on statements"
    CONFIRM_INCOME = "income to confirm"
    CONFIRM_EXPENSE = "expense to confirm"
    FX_GAIN = "fx gain"
    FX_LOSS = "fx loss"


@dataclass(frozen=True)
class Named:
    """The account that a person named, under one of the categories."""

    category: Category
    name: str


@dataclass(frozen=True)
class Line:
    of: UUID | Side | Category | Named  # an own account, or what the account is of
    direction: Direction
    amount: Decimal
    currency: str
    rate: Decimal | None = None
    # Of the second side of a transfer, where the lines of its own day are not those of the entry.
    on: date | None = None
    memo: str | None = None
    source: UUID | None = None


@dataclass(frozen=True)
class Entry:
    id: UUID
    on: date
    memo: str
    lines: tuple[Line, ...]
    source: UUID  # the row that it is of, or the account of the reading that prints the balance
    # The days that no file covers, where money that no row explains moved in them.
    gap: tuple[date, date] | None = None
    evidence: tuple[Evidence, ...] = ()


def evidence_of(events: Iterable[Event], *, counted: bool = True) -> tuple[Evidence, ...]:
    """The rows of these events as what a transaction rests on. Of the rows of one event, one is counted, and none
    that was struck out."""
    return tuple(
        Evidence(
            "row",
            row.file_id,
            row.on,
            row.money_in,
            row.amount,
            row.currency,
            row.id,
            row.position,
            counted and at == 0 and not row.void,
            row.text,
        )
        for event in events
        for at, row in enumerate(event.rows)
    )


def cash_of(events: Iterable[Event]) -> tuple[Evidence, ...]:
    """The withdrawals that cash was taken out by, as what a note of what it paid rests on. It names no row: a word on
    that note says nothing of the withdrawal."""
    return tuple(
        Evidence(
            "cash",
            row.file_id,
            row.on,
            row.money_in,
            row.amount,
            row.currency,
            position=row.position,
            counted=False,
            text=row.text,
        )
        for event in events
        for row in event.rows
    )


Rates = Callable[[str, date], Decimal | None]

_MEMOS = {
    Side.OPENING: "Opening balance",
    Side.UNEXPLAINED: "Balance that no statement row explains",
    Side.ON_STATEMENT: "Unexplained on a statement",
}


@dataclass(frozen=True)
class Broker:
    """An account of a broker whose files only list what it holds: no row of it can pair with a transfer."""

    name: str  # the `bank_of` its institution
    currency: str
    account_id: UUID


class Book:
    def __init__(self, base: str, rates: Rates, brokers: Sequence[Broker] = ()) -> None:
        self.base, self.rates, self.brokers = base, rates, brokers
        self.read_until: Mapping[UUID, date] = {}  # by account: the last day that its statements cover

    def value(self, event: Event) -> Decimal | None:
        """The amount in the base currency. `None`: no rate is stored for its currency."""
        if event.first.currency == self.base:
            return event.first.amount
        rate = self.rates(event.first.currency, event.first.on)
        return None if rate is None else to_money(event.first.amount * rate)

    def _line(
        self, of: UUID | Side | Category | Named, money_in: bool, amount: Decimal, currency: str, on: date
    ) -> Line:
        rate = None if currency == self.base else self.rates(currency, on)
        return Line(of, Direction.DEBIT if money_in else Direction.CREDIT, amount, currency, rate)

    def of_line(self, event: Event) -> Entry:
        """The entry that a line makes by itself, for a note that stands for it and that a person has put right."""
        return self._entry(event, self.read_until)

    def _broker(self, event: Event) -> UUID | None:
        """The account of the broker that the movement names, one of its currency before another."""
        named = [
            (of.currency != event.first.currency, str(of.account_id), of.account_id)
            for of in self.brokers
            if any(names(row.text, of.name) for row in event.rows)
        ]
        return min(named)[2] if named else None

    def _other_side(self, event: Event, read_until: Mapping[UUID, date]) -> UUID | Side | Category | Named:
        row = event.first
        if row.cash:  # the person said which account of theirs the money went to
            return row.cash
        # An account that a person named for the movement wins over the broker that the row names.
        if not event.account and event.category in _WITH_A_BROKER and (broker := self._broker(event)):
            return broker
        if event.category in OWN_MOVE:
            shows_by = row.on + timedelta(days=-EARLIEST if row.money_in else LATEST)
            if (
                read_until
                and row.on > max(read_until.values()) - WAITS
                and any(last < shows_by for account, last in read_until.items() if account != row.account_id)
            ):
                return Side.IN_TRANSIT
            # The card is not in the books, so its bill is all that is known of what was bought with it.
            return Side.CARD_BILL if event.category is Category.CARD_REPAYMENT and not row.money_in else Side.OUTSIDE
        if CATEGORIES[event.category].type is None:
            return Side.CONFIRM_INCOME if row.money_in else Side.CONFIRM_EXPENSE
        return Named(event.category, event.account) if event.account else event.category

    def _split(self, event: Event) -> Entry:
        """One line for each share that a person gave. What the shares leave of the money is to confirm."""
        row = event.first
        lines = [self._line(row.account_id, row.money_in, row.amount, row.currency, row.on)]
        left = row.amount
        for part in event.split:
            of = Named(part.category, part.account) if part.account else part.category
            lines.append(self._line(of, not row.money_in, part.amount, row.currency, row.on))
            left -= part.amount
        if left:
            side = Side.CONFIRM_INCOME if row.money_in else Side.CONFIRM_EXPENSE
            way = not row.money_in if left > 0 else row.money_in  # more shares than money go the other way
            lines.append(self._line(side, way, abs(left), row.currency, row.on))
        return Entry(event.id, row.on, row.text, tuple(lines), row.id, evidence=evidence_of([event]))

    def _entry(self, event: Event, read_until: Mapping[UUID, date], held: Collection[UUID] = ()) -> Entry:
        row = event.first
        if event.void or event.id in held:  # it is a transaction still, with no line in any report
            return Entry(event.id, row.on, row.text, (), row.id, evidence=evidence_of([event]))
        if event.other is not None:
            return self._transfer(event, event.other)
        if event.split:
            return self._split(event)
        side = self._other_side(event, read_until)
        # Money in transit is kept in the base currency, at the rate of the day that it left.
        value = self.value(event) if side is Side.IN_TRANSIT else None
        amount, currency = (row.amount, row.currency) if value is None else (value, self.base)
        lines = (
            self._line(row.account_id, row.money_in, row.amount, row.currency, row.on),
            self._line(side, not row.money_in, amount, currency, row.on),
        )
        return Entry(event.id, row.on, row.text, lines, row.id, evidence=evidence_of([event]))

    def _transfer(self, out: Event, into: Event, short_of: Side | Category = Category.FEES) -> Entry:
        """One entry for the money that left one own account and arrived at another. Each side goes through the money in
        transit on its own day, at the rate of the day that the money left. In one currency, what arrived short of what
        left, or beyond it, is a posting of its own: of `short_of`, the fee that was taken on the way."""
        sent, got = out.first, into.first
        left = self.value(out)
        amount, currency = (sent.amount, sent.currency) if left is None else (left, self.base)
        lines = [
            self._line(sent.account_id, False, sent.amount, sent.currency, sent.on),
            self._line(Side.IN_TRANSIT, True, amount, currency, sent.on),
        ]
        own = self._line(got.account_id, True, got.amount, got.currency, sent.on)
        arrived = [own, self._line(Side.IN_TRANSIT, False, amount, currency, sent.on)]
        if into.exchanged:
            difference = to_money(got.amount * (own.rate or 1)) - left
            if difference:
                side = Side.FX_GAIN if difference > 0 else Side.FX_LOSS
                arrived.append(self._line(side, difference < 0, abs(difference), self.base, got.on))
        elif short := sent.amount - got.amount:
            arrived.append(self._line(short_of, short > 0, abs(short), got.currency, sent.on))
        lines += [replace(line, on=got.on, memo=got.text, source=got.id) for line in arrived]
        return Entry(out.id, sent.on, sent.text, tuple(lines), sent.id, evidence=evidence_of([out, into]))

    def between(self, out: Event, into: Event) -> Entry:
        """The entry of two lines that a note says are one movement, each side on its own day. What arrived short of
        what left, or beyond it, is to confirm."""
        sent, got = out.first, into.first
        side = Side.CONFIRM_EXPENSE if sent.amount > got.amount else Side.CONFIRM_INCOME
        return self._transfer(out, replace(into, exchanged=sent.currency != got.currency), side)

    def _from_cash(self, entry: Entry, part: Decimal, withdrawals: Sequence[Event]) -> Entry:
        """A receipt of what cash paid: `part` of it is money that was taken out before, which is not spent twice."""
        paid, *rest = entry.lines  # the first line is that of the account of the cash
        left = [replace(paid, amount=paid.amount - part)] if paid.amount > part else []
        back = self._line(Side.CONFIRM_EXPENSE, False, part, paid.currency, entry.on)
        return replace(entry, lines=(*left, *rest, back), evidence=(*entry.evidence, *cash_of(withdrawals)))

    def _balances(
        self,
        account: UUID,
        listings: Sequence[Listing],
        events: Sequence[Event],
        typed: Sequence[TypedMove],
        amounts: Mapping[UUID, Decimal],
    ) -> Iterable[Entry]:
        """The first balance of an own account, and what the rows leave open of each later one. `typed` is what a
        person typed on it that no file lists: it is money that moved too. `amounts`: of the rows read wrong."""
        printed = [of for of in listings if of.printed]
        # Of two files of the same days the one with more rows is the fuller: it has the last word on the balance.
        first = min(printed, key=lambda of: (of.printed.start, of.printed.end, -len(of.rows), of.printed.opening))
        currency, start = first.currency, first.printed.start
        typed = [of for of in typed if of.currency == currency]
        # What a person typed before the first printed balance is in that balance already, and so is an opening
        # balance that they typed for the day of it.
        opening = first.printed.opening - sum(
            signed(of) for of in typed if of.on < start or of.opening and of.on == start
        )
        checks = [(uuid5(NAMESPACE, f"{account} opening"), Side.OPENING, start, opening, first, None)]
        added, seen, until = opening, set[UUID](), first.printed.end
        for listing in sorted(
            printed, key=lambda of: (of.printed.end, of.printed.start, len(of.rows), of.printed.closing, of.order)
        ):
            balance = listing.printed
            seen.add(listing.file_id)
            # Not a row that only a later statement lists: on the last day, or a purchase that the card posts late.
            reached = added + sum(
                amounts.get(event.id, signed(event.first))
                for event in events
                if not event.void and (event.first.on < balance.start or any(row.file_id in seen for row in event.rows))
            )
            reached += sum(signed(of) for of in typed if of.on <= balance.end)
            missing = to_money(balance.closing - reached)
            if missing:
                # The file prints both balances, so what its own rows leave open is money that it did not show right.
                inside = left_open(listing, printed, events, typed, amounts)
                of_this_file = f"{account} {listing.reading_account_id}"
                if inside:
                    entry_id = uuid5(NAMESPACE, f"{of_this_file} rows")
                    checks.append((entry_id, Side.ON_STATEMENT, balance.end, inside, listing, None))
                if between := missing - inside:
                    gap = (until, balance.start) if until < balance.start else None
                    checks.append(
                        (uuid5(NAMESPACE, of_this_file), Side.UNEXPLAINED, balance.start, between, listing, gap)
                    )
                added += missing
            until = max(until, balance.end)
        for entry_id, side, on, amount, of, gap in checks:
            if amount := to_money(amount):
                lines = (
                    self._line(account, amount > 0, abs(amount), currency, on),
                    self._line(side, amount < 0, abs(amount), currency, on),
                )
                printed_in = (Evidence(side.value, of.file_id, on, amount > 0, abs(amount), currency),)
                yield Entry(entry_id, on, _MEMOS[side], lines, of.reading_account_id, gap, printed_in)

    def entries(
        self,
        events: Sequence[Event],
        accounts: Mapping[UUID, Sequence[Listing]],
        stood_for: Mapping[UUID, UUID] = {},  # the events that a typed entry stands for, which makes its own
        typed: Sequence[TypedMove] = (),  # what a person typed that no file lists
        amounts: Mapping[UUID, Decimal] = {},  # what each row that was read wrong moved in truth
        held: Collection[UUID] = (),  # the receipts that no line stands for and that are not money of their own
        # By event and place 0, of a receipt of cash: what of it was taken out before, and by which withdrawals.
        spent: Mapping[tuple[UUID, int], tuple[Decimal, Sequence[Event]]] = {},
    ) -> list[Entry]:
        by_account: defaultdict[UUID, list[Event]] = defaultdict(list)
        for event in events:
            if event.id not in held:
                by_account[event.first.account_id].append(event)
        read_until = {
            account: max(of.printed.end for of in listings if of.printed)
            for account, listings in accounts.items()
            if any(of.printed for of in listings)
        }
        self.read_until = read_until
        entries = []
        for event in events:
            # Of a transfer, the side that the money left makes the one entry.
            if event.id in stood_for or event.other is not None and event.first.money_in:
                continue
            entry = self._entry(event, read_until, held)
            entries.append(self._from_cash(entry, *spent[event.id, 0]) if (event.id, 0) in spent else entry)
        for account, listings in accounts.items():
            if account in read_until:
                on_it = [of for of in typed if of.account_id == account]
                entries += self._balances(account, listings, by_account[account], on_it, amounts)
        return entries
