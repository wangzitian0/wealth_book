"""What the printed balances show to be wrong in a reading of a statement, whether another reading of the same file
checks better, and what the model is told when it reads again. Nothing here changes a number.

For each account and currency: the opening balance plus the rows is the closing balance, each balance printed beside a
row follows from the one before it, each row has a date, an amount and a direction, and no date is outside the period.
Of a list of holdings: the units of a line times its price are its value, and the values add up to the printed total.
The model is not asked again about a list.
"""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from itertools import takewhile

from wealth_book.extraction.table import Account, Holding, HoldingList, Row, moved
from wealth_book.money import to_money

_BEFORE_PERIOD = timedelta(days=7)  # a bank may book a row of the last days before the period
_ROWS_NAMED = 20
_LINES = 30

# What a list of holdings may round away: a price is printed to fewer places than it has.
_OF_A_UNIT = Decimal("0.01")  # of the value of a line, for each unit of it
_OF_A_LINE = Decimal("0.005")  # of the value of a line, or of the total of a list, as a share of it
_AT_LEAST, _AT_LEAST_OF_A_TOTAL = Decimal("0.001"), Decimal("0.05")

_TURNED = (
    "the opening balance plus the rows gives the closing balance only if both balances are what the holder owes, as on "
    "a credit card, and you did not say that this is a card. If it is one, set card to true. If it is not, money in and "
    "money out are swapped: read again which column or mark of the page says which."
)

_HEADER = """

Check results of your previous answer:
Code compared your previous answer for this document with the balances that it prints. Each line below is one check
that failed, over all pages of the document; you are shown again the pages that it is about.
Read them again and correct the answer. Copy only what the document prints.
Never add, drop or change a value only to make a check pass: what the pages do not print is not there.
"""
_END = "End of check results. Every rule above stays in force.\n"


@dataclass(frozen=True)
class Finding:
    """One failed check."""

    account: Account
    currency: str | None
    says: str  # to the model
    rows: tuple[Row, ...] = ()  # where it shows; none: anywhere in the account


@dataclass(frozen=True)
class _Ledger:
    """What a reading says of one account in one currency."""

    account: Account
    currency: str | None
    rows: list[Row]
    opening: Decimal | None
    closing: Decimal | None

    @property
    def difference(self) -> Decimal | None:
        """Closing - (opening + money in - money out). `None`: an end is not printed."""
        if self.opening is None or self.closing is None:
            return None
        return self.closing - self.opening - moved(self.rows)


def _ledgers(accounts: list[Account]) -> list[_Ledger]:
    found = []
    for account in accounts:
        for currency in dict.fromkeys([*(of.currency for of in account.balances), *(r.currency for r in account.rows)]):
            ends = {of.kind: of.amount for of in account.balances if of.currency == currency}
            rows = [row for row in account.rows if row.currency == currency]
            found.append(_Ledger(account, currency, rows, ends.get("opening"), ends.get("closing")))
    return found


def _signed(row: Row) -> Decimal:
    return row.amount if row.direction == "in" else -row.amount


def _walk(rows: list[Row], running: Decimal | None) -> list[tuple[Row, Row, Decimal]]:
    """The steps to a printed balance that do not add up: the row before, the row, and what the balance should be.

    A bank may print one balance for a day of several rows. Then the rows without one count towards the next balance,
    and a balance beside the first row of the day may already hold the rest of that day.
    """
    broken = []
    for place, row in enumerate(rows):
        running = None if running is None else running + _signed(row)
        if row.balance_after is None:
            continue
        rest = Decimal(0)
        if running is not None and row.balance_after != running:
            same_day = takewhile(
                lambda other: other.date == row.date and other.balance_after is None, rows[place + 1 :]
            )
            rest = sum(map(_signed, same_day), Decimal(0))
            if row.balance_after != running + rest:
                broken.append((rows[max(place - 1, 0)], row, running))
                rest = Decimal(0)
        running = row.balance_after - rest
    return broken


def _breaks(ledger: _Ledger) -> list[tuple[Row, Row, Decimal]]:
    """The breaks of the running balance. A statement may print the newest row first."""
    rows = [row for row in ledger.rows if row.amount is not None and row.direction]
    return min(_walk(rows, ledger.opening), _walk(rows[::-1], ledger.opening), key=len)


def _unread(ledger: _Ledger) -> list[Row]:
    return [row for row in ledger.rows if row.date is None or row.amount is None or not row.direction]


def _outside(ledger: _Ledger) -> list[Row]:
    days = {of.kind: of.on for of in ledger.account.balances if of.on}
    if "opening" not in days or "closing" not in days:
        return []
    first, last = days["opening"] - _BEFORE_PERIOD, days["closing"]
    return [row for row in ledger.rows if row.date and not first <= row.date <= last]


def _named(rows: list[Row] | tuple[Row, ...]) -> str:
    """Rows by their day, amount and direction: what the model can find again. No words of the file."""
    named = [
        f"{row.date or 'no date'} {'no amount' if row.amount is None else f'{row.amount:f}'} {row.direction or ''}"
        for row in rows[:_ROWS_NAMED]
    ]
    more = len(rows) - _ROWS_NAMED
    return "; ".join(name.strip() for name in named) + (f" and {more} more" if more > 0 else "")


def findings(accounts: list[Account]) -> list[Finding]:
    found = [Finding(account, None, _TURNED) for account in accounts if account.turned]
    for ledger in _ledgers(accounts):
        of = (ledger.account, ledger.currency)
        breaks, difference = _breaks(ledger), ledger.difference
        if difference:
            gap = abs(difference)
            same = [row for row in ledger.rows if row.amount == gap]
            half = [row for row in ledger.rows if row.amount and row.amount * 2 == gap]
            says = (
                f"the opening balance {ledger.opening:f} plus the rows gives {ledger.closing - difference:f}, but the "
                f"closing balance is {ledger.closing:f}. The difference is {difference:f}. Look for a missing row, a "
                "row read twice, a wrong amount or a wrong direction."
            )
            if same:
                says += f" Rows of exactly this amount: {_named(same)}."
            if half:
                says += f" Rows of half this amount, as of a wrong direction: {_named(half)}."
            where = tuple(row for before, after, _ in breaks for row in (before, after)) or (*same, *half)
            found.append(Finding(*of, says, where))
        for before, row, expected in breaks[:_LINES]:
            says = (
                f"the printed balance {row.balance_after:f} after the row {_named([row])} does not follow from the "
                f"balance before it, which gives {expected:f}. A row before it is missing, or an amount, a direction or "
                "that balance is wrong."
            )
            found.append(Finding(*of, says, (before, row)))
        if unread := _unread(ledger):
            says = f"these rows have no date, amount or direction: {_named(unread)}."
            found.append(Finding(*of, says, tuple(unread)))
        if outside := _outside(ledger):
            says = (
                f"these rows have dates outside the statement period: {_named(outside)}. Read the printed date again, "
                "and do not swap day and month."
            )
            found.append(Finding(*of, says, tuple(outside)))
    return found


def feedback(wrong: list[Finding], accounts: list[Account]) -> str:
    """The failed checks as the end of a prompt. It holds dates and amounts of the reading, and no words of the file."""
    lines = []
    for number, finding in enumerate(wrong[:_LINES], start=1):
        name = f"in {finding.currency or 'the account'}"
        if len(accounts) > 1:
            name = f"account ending {finding.account.number or 'unknown'}, {name}"
        if finding.account.card:
            name += " (what the holder owes is below zero here)"
        lines.append(f"{number}. {name}: {finding.says}\n")
    return "".join([_HEADER, *lines, _END])


def unproven(accounts: list[Account]) -> bool:
    """Whether the printed ends do not prove the rows of some account: one is missing, or they do not add up. A
    receipt is a statement of no account and has none."""
    return any(ledger.difference != 0 for ledger in _ledgers(accounts) if not ledger.account.receipt)


def better(new: list[Account], old: list[Account]) -> bool:
    """Whether a reading checks better than another one of the same file. It never checks less: it keeps as many
    printed balances and holdings, and has fewer rows only when more of its sums add up."""

    def held(accounts: list[Account]) -> int:
        return sum(len(account.listed.holdings) for account in accounts if account.listed)

    def score(accounts: list[Account]) -> tuple:
        ledgers = _ledgers(accounts)
        differences = [ledger.difference for ledger in ledgers if ledger.difference is not None]
        wrong = [difference for difference in differences if difference]
        return (
            len(wrong),
            # Each break is a part of the file that does not add up: fewer of them count before a smaller sum.
            sum(len(_breaks(ledger)) for ledger in ledgers),
            sum(map(abs, wrong), Decimal(0)),
            sum(len(_unread(ledger)) + len(_outside(ledger)) for ledger in ledgers),
            len(wrong) - len(differences),  # the more that add up, the better
            sum(account.turned for account in accounts),  # a card that is said to be one, or rows read the right way
        )

    def size(accounts: list[Account], name: str) -> int:
        return sum(len(getattr(account, name)) for account in accounts)

    if size(new, "balances") < size(old, "balances") or held(new) < held(old):
        return False
    of_new, of_old = score(new), score(old)
    # Fewer rows may make a sum come closer by chance: only a sum that then adds up speaks for them.
    if size(new, "rows") < size(old, "rows") and not of_new[0] < of_old[0]:
        return False
    return of_new < of_old


@dataclass(frozen=True)
class HoldingCheck:
    """A figure that a list of holdings prints and that its other figures do not give."""

    currency: str | None
    difference: Decimal  # the printed figure less what the others give
    says: str  # to the person


def _of(amount: Decimal, currency: str | None) -> str:
    return f"{currency} {amount:,.2f}" if currency else f"{amount:,.2f}"


def _given(line: Holding) -> Decimal | None:
    """Units times price. `None`: the list does not print both."""
    if line.units is None or line.price is None:
        return None
    return line.units * line.price / (100 if line.bond else 1)


def holding_checks(listed: HoldingList) -> list[HoldingCheck]:
    """What of a list does not add up. The total is checked where all lines are of one currency."""
    found = []
    for line in listed.holdings:
        given = _given(line)
        if given is None or line.value is None:
            continue
        rounded = max(_AT_LEAST, abs(line.units) * _OF_A_UNIT, abs(line.value) * _OF_A_LINE)
        if abs(line.value - given) > rounded:
            says = (
                f"{line.symbol or line.name}: {line.units.normalize():,f} units at {line.price.normalize():,f} make "
                f"{_of(given, line.currency)}, and the list prints {_of(line.value, line.currency)}."
            )
            found.append(HoldingCheck(line.currency, to_money(line.value - given), says))
    currencies = {line.currency for line in listed.holdings if line.currency}
    if listed.total is not None and len(currencies) <= 1:
        currency = next(iter(currencies), None)
        # A line that prints no value counts with units times price, as it is held.
        values = (_given(line) if line.value is None else line.value for line in listed.holdings)
        lines = sum((value for value in values if value is not None), Decimal(0))
        if abs(listed.total - lines) > max(_AT_LEAST_OF_A_TOTAL, abs(listed.total) * _OF_A_LINE):
            says = (
                f"The lines of the list of holdings add up to {_of(lines, currency)}, and it prints "
                f"{_of(listed.total, currency)} as their total."
            )
            found.append(HoldingCheck(currency, to_money(listed.total - lines), says))
    return found
