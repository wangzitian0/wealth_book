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

from wealth_book.book.accounts import Listing, bank_of, names
from wealth_book.book.categories import CATEGORIES, OWN_MOVE, Category
from wealth_book.book.resolution import EARLIEST, LATEST, NAMESPACE, Event, TypedMove, left_open, signed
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


@dataclass(frozen=True)
class Broker:
    """An account whose files list what it holds."""

    name: str  # the `bank_of` its institution
    currency: str
    account_id: UUID
    securities: frozenset[str]  # the symbols and names that its lists ever showed
    without_money: bool  # its files only list: no row of it can pair with a transfer
    by_name: bool  # and no account with money has its name: a row that names it went to it


class Book:
    def __init__(self, base: str, rates: Rates, brokers: Sequence[Broker] = (), banks: Mapping[UUID, str] = {}) -> None:
        self.base, self.rates, self.brokers = base, rates, brokers
        self.banks = banks  # the `bank_of` of each own account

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

    def _showing(self, event: Event) -> list[Broker]:
        """The accounts without money of the one broker whose lists show a security that a purchase or sale names.
        Nothing where the row is of an account that lists holdings itself, or names another institution."""
        own = event.first.account_id
        others = set(self.banks.values()) - {"", self.banks.get(own)}
        if (
            event.category is not Category.INVESTMENT_TRADE
            or any(of.account_id == own for of in self.brokers)
            or any(names(row.text, bank) for row in event.rows for bank in others)
        ):
            return []
        showing = []
        for of in self.brokers:
            # Not a number, which can be units or a reference, and not one or two letters, which can be a word.
            said = {key for key in map(bank_of, of.securities) if len(key) > 2 and not key.isdigit()}
            if any(names(row.text, key) for row in event.rows for key in said):
                showing.append(of)
        one = len({of.name or of.account_id for of in showing}) == 1
        return showing if one and all(of.without_money for of in showing) else []

    def _broker(self, event: Event) -> UUID | None:
        """The account of the broker that the movement names, else of the one that lists the security that it names,
        one of its currency before another."""
        named = [of for of in self.brokers if of.by_name and any(names(row.text, of.name) for row in event.rows)]
        found = [
            (of.currency != event.first.currency, str(of.account_id), of.account_id)
            for of in named or self._showing(event)
        ]
        return min(found)[2] if found else None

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
                if event.first.on < balance.start or any(row.file_id in seen for row in event.rows)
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
                yield Entry(entry_id, on, _MEMOS[side], lines, of.reading_account_id, gap)

    def entries(
        self,
        events: Sequence[Event],
        accounts: Mapping[UUID, Sequence[Listing]],
        stood_for: Mapping[UUID, UUID] = {},  # the events that a typed entry stands for, which makes its own
        typed: Sequence[TypedMove] = (),  # what a person typed that no file lists
        amounts: Mapping[UUID, Decimal] = {},  # what each row that was read wrong moved in truth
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
                entries += self._balances(account, listings, by_account[account], on_it, amounts)
        return entries
