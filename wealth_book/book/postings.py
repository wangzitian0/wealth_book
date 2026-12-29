"""The entries of the books: one for each event, and those for the balances that the files print and the rows do not
explain. The same rows give the same entries with the same ids.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid5

from wealth_book.book.accounts import Listing, names
from wealth_book.book.categories import CATEGORIES, OWN_MOVE, Category
from wealth_book.book.resolution import EARLIEST, LATEST, NAMESPACE, Event, TypedMove
from wealth_book.ledger import Direction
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


@dataclass(frozen=True)
class Entry:
    id: UUID
    on: date
    memo: str
    lines: tuple[Line, ...]
    source: UUID  # the row that it is of, or the account of the reading that prints the balance
    # The days that no file covers, where money that no row explains moved in them.
    gap: tuple[date, date] | None = None


Rates = Callable[[str, date], Decimal | None]

_MEMOS = {
    Side.OPENING: "Opening balance",
    Side.UNEXPLAINED: "Balance that no statement row explains",
    Side.ON_STATEMENT: "Unexplained on a statement",
}


def _signed(event: Event) -> Decimal:
    return event.first.amount if event.first.money_in else -event.first.amount


def _sum_of(typed: Iterable[TypedMove]) -> Decimal:
    return sum((of.amount if of.money_in else -of.amount for of in typed), Decimal(0))


@dataclass(frozen=True)
class Broker:
    """An account of a broker whose files only list what it holds: no row of it can pair with a transfer."""

    name: str  # the `bank_of` its institution
    currency: str
    account_id: UUID


class Book:
    def __init__(self, base: str, rates: Rates, brokers: Sequence[Broker] = ()) -> None:
        self.base, self.rates, self.brokers = base, rates, brokers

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

    def _entry(self, event: Event, read_until: Mapping[UUID, date]) -> Entry:
        row, other = event.first, event.other
        if other is None:
            side = self._other_side(event, read_until)
            # Money in transit is kept in the base currency, at the rate of the day that it left.
            value = self.value(event) if side is Side.IN_TRANSIT else None
            amount, currency = (row.amount, row.currency) if value is None else (value, self.base)
            lines = (
                self._line(row.account_id, row.money_in, row.amount, row.currency, row.on),
                self._line(side, not row.money_in, amount, currency, row.on),
            )
            return Entry(event.id, row.on, row.text, lines, row.id)
        # Both sides go through the money in transit, at the rate of the day that the money left.
        out = other if row.money_in else event
        left = self.value(out)
        amount, currency = (out.first.amount, out.first.currency) if left is None else (left, self.base)
        own = self._line(row.account_id, row.money_in, row.amount, row.currency, out.first.on)
        lines = [own, self._line(Side.IN_TRANSIT, not row.money_in, amount, currency, out.first.on)]
        if event is not out and event.exchanged:
            difference = to_money(row.amount * (own.rate or 1)) - left
            if difference:
                side = Side.FX_GAIN if difference > 0 else Side.FX_LOSS
                lines.append(self._line(side, difference < 0, abs(difference), self.base, row.on))
        return Entry(event.id, row.on, row.text, tuple(lines), row.id)

    def _balances(
        self, account: UUID, listings: Sequence[Listing], events: Sequence[Event], typed: Sequence[TypedMove]
    ) -> Iterable[Entry]:
        """The first balance of an own account, and what the rows leave open of each later one. `typed` is what a
        person typed on it that no file lists: it is money that moved too."""
        printed = [of for of in listings if of.printed]
        # Of two files of the same days the one with more rows is the fuller: it has the last word on the balance.
        first = min(printed, key=lambda of: (of.printed.start, of.printed.end, -len(of.rows), of.printed.opening))
        currency, start = first.currency, first.printed.start
        typed = [of for of in typed if of.currency == currency]
        # What a person typed before the first printed balance is in that balance already, and so is an opening
        # balance that they typed for the day of it.
        opening = first.printed.opening - _sum_of(of for of in typed if of.on < start or of.opening and of.on == start)
        checks = [(uuid5(NAMESPACE, f"{account} opening"), Side.OPENING, start, opening, first, None)]
        added, seen, until = opening, set[UUID](), first.printed.end
        for listing in sorted(
            printed, key=lambda of: (of.printed.end, of.printed.start, len(of.rows), of.printed.closing, of.order)
        ):
            balance = listing.printed
            seen.add(listing.file_id)
            # Not a row that only a later statement lists: on the last day, or a purchase that the card posts late.
            reached = added + sum(
                _signed(event)
                for event in events
                if event.first.on < balance.start or any(row.file_id in seen for row in event.rows)
            )
            reached += _sum_of(of for of in typed if of.on <= balance.end)
            missing = to_money(balance.closing - reached)
            if missing:
                # The file prints both balances, so what its own rows leave open is money that it did not show right.
                inside = _left_open(listing, printed, events, typed)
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
                yield Entry(entry_id, on, _MEMOS[side], lines, of.reading_account_id, gap)

    def entries(
        self,
        events: Sequence[Event],
        accounts: Mapping[UUID, Sequence[Listing]],
        stood_for: Mapping[UUID, UUID] = {},  # the events that a typed entry stands for, which makes its own
        typed: Sequence[TypedMove] = (),  # what a person typed that no file lists
    ) -> list[Entry]:
        by_account: defaultdict[UUID, list[Event]] = defaultdict(list)
        for event in events:
            by_account[event.first.account_id].append(event)
        read_until = {
            account: max(of.printed.end for of in listings if of.printed)
            for account, listings in accounts.items()
            if any(of.printed for of in listings)
        }
        entries = [self._entry(event, read_until) for event in events if event.id not in stood_for]
        for account, listings in accounts.items():
            if account in read_until:
                on_it = [of for of in typed if of.account_id == account]
                entries += self._balances(account, listings, by_account[account], on_it)
        return entries


def _left_open(
    listing: Listing, printed: Iterable[Listing], events: Iterable[Event], typed: Iterable[TypedMove]
) -> Decimal:
    """What the rows of these days leave open between the two balances.

    Another file of the same account and days, such as a CSV beside its PDF, adds its rows.
    """
    balance = listing.printed
    of_the_days = {of.file_id for of in printed if (of.printed.start, of.printed.end) == (balance.start, balance.end)}
    moved = sum(_signed(event) for event in events if any(row.file_id in of_the_days for row in event.rows))
    moved += _sum_of(of for of in typed if balance.start < of.on <= balance.end)
    return to_money(balance.closing - balance.opening - moved)
