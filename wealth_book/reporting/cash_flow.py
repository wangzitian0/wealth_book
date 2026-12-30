"""Where the cash of a period came from and went, from the entries that touch cash.

Cash is what the bank accounts hold and the money on its way between two of them. An entry that moves it says by its
other side what the movement was. A balance that a file states is no movement: the first one of an account on the
first day is part of the cash at the beginning, any other one is an adjustment of its own. A movement is taken at the
rate of its day and the two ends at the rate of theirs; the difference is the effect of the rates, and so is what the
two sides of an exchange differ by.
"""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import ledger
from wealth_book.ledger import AccountType, CashFlowType, Nature
from wealth_book.reporting.books import ZERO, Books, closing, missing_rates, told_apart, unrated

_CASH = (Nature.BANK, Nature.IN_TRANSIT)
_SECTIONS = ("Operating", "Investing", "Financing")
_HKFRS = "personal_hkfrs_like"

# What a person said the cash of a typed line was, and on which types of account it can be said of one.
_SAID = {
    CashFlowType.INVESTMENT_TRADE: ("Investing", (AccountType.ASSET,)),
    CashFlowType.LOAN_PRINCIPAL: ("Financing", (AccountType.LIABILITY,)),
    CashFlowType.CARD_REPAYMENT: ("Financing", (AccountType.LIABILITY,)),
    CashFlowType.SETTLEMENT: ("Operating", (AccountType.ASSET, AccountType.LIABILITY)),
}
# The activity of the cash that moves against an account of each nature. Every other one is operating.
_BY_NATURE = {
    **dict.fromkeys(
        (
            Nature.INVESTMENT,
            Nature.FUND,
            Nature.RESTRICTED_COMPENSATION,
            Nature.PROPERTY,
            Nature.INVESTMENT_PROPERTY,
            Nature.RETIREMENT_AND_INSURANCE,
            Nature.RECEIVABLE,
            Nature.OTHER_ASSET,
            Nature.INVESTMENT_GAIN,
            Nature.INVESTMENT_FEE,
            Nature.INVESTMENT_LOSS,
        ),
        "Investing",
    ),
    **dict.fromkeys(
        (
            Nature.CARD,
            Nature.LOAN,
            Nature.MORTGAGE,
            Nature.OTHER_LIABILITY,
            Nature.OUTSIDE,
            Nature.OWNER_EQUITY,
            Nature.OPENING,
        ),
        "Financing",
    ),
}
# The two standards differ in where interest and dividends go.
_UNDER_HKFRS = {
    Nature.INTEREST_INCOME: "Investing",
    Nature.DIVIDEND_INCOME: "Investing",
    Nature.INTEREST_EXPENSE: "Financing",
}


def _activity(account: ledger.Account, each: ledger.Line, standard: str | None) -> str:
    """Of the cash that moved against a line: what a person said on the line, else what the account is, else what the
    category of the line says."""
    if each.cash_flow_type and account.type in _SAID[each.cash_flow_type][1]:
        return _SAID[each.cash_flow_type][0]
    if account.nature is not None:
        said = _UNDER_HKFRS.get(account.nature) if standard == _HKFRS else None
        return said or _BY_NATURE.get(account.nature, "Operating")
    # Equity is on a line of its own only where a person typed it: what an owner put in or took out.
    if account.type is AccountType.EQUITY:
        return "Financing"
    if each.category == "INVESTMENT_INCOME":
        return "Investing"
    if standard == _HKFRS and each.category in ("INTEREST", "INTEREST_EXPENSE"):
        return "Investing" if each.category == "INTEREST" else "Financing"
    return "Operating"


def _months_between(first: date | None, last: date | None) -> list[str]:
    """The months that lie between the two days that an unexplained difference carries."""
    if first is None or last is None:
        return []
    day, months = first + timedelta(days=1), []
    while day < last:
        months.append(f"{day:%Y-%m}")
        day = date(day.year + day.month // 12, day.month % 12 + 1, 1)
    return months


def _delta(each: ledger.Line, amount: Decimal) -> Decimal:
    """What the line does to the cash: above zero for a debit."""
    return ledger.sign(each, AccountType.ASSET) * amount


def cash_flow(books: Books, start: date, end: date) -> dict:
    held = [entry for entry in books.entries if entry.day <= end]  # day by day
    missing = unrated(books, held)
    prior = start - timedelta(days=1) if start > date.min else start
    # Of each cash account and currency: before the period, up to its end, and what was booked inside it.
    before: defaultdict[tuple, Decimal] = defaultdict(Decimal)
    until: defaultdict[tuple, Decimal] = defaultdict(Decimal)
    booked: defaultdict[tuple, Decimal] = defaultdict(Decimal)
    # The balances stated on the first day: in the base currency, and by currency where there is no rate.
    opened, adjustment, spread = ZERO, ZERO, ZERO
    stated: list[tuple[ledger.Entry, Decimal]] = []  # the entries that the adjustment is made of
    opened_unconverted: defaultdict[str, Decimal] = defaultdict(Decimal)
    moved: dict[tuple, list] = {}  # by activity, other account and direction: the line of the report
    gaps, reasons = set[str](), set[str]()
    late = set[str]()  # the accounts of which the first balance is inside the period
    first_day: dict[UUID, date] = {}  # of each cash account
    for entry in held:
        cash, others = [], []
        for each in entry.lines:
            (cash if books.accounts[each.account_id].nature in _CASH else others).append(each)
        if not cash:
            continue
        for each in cash:
            first_day.setdefault(each.account_id, entry.day)
        value = ZERO  # of the movement, in the base currency
        for each in cash:
            key = (each.account_id, each.currency)
            until[key] += _delta(each, each.amount)
            if entry.day < start:
                before[key] += _delta(each, each.amount)
            elif each.currency not in missing:
                in_base = _delta(each, ledger.base_amount(each, books.base))
                booked[key] += in_base
                value += in_base
        if entry.day < start or not others:
            continue
        kinds = {books.accounts[each.account_id].type for each in others}
        opening = any(books.accounts[each.account_id].nature is Nature.OPENING for each in others)
        # A balance that a file or a person states, or that a file does not explain: its one other side is cash.
        if opening or AccountType.EQUITY in kinds and not entry.typed:
            if entry.day == start and all(first_day[each.account_id] == start for each in cash):
                opened += value
                for each in cash:
                    if each.currency in missing:
                        opened_unconverted[each.currency] += _delta(each, each.amount)
                continue
            adjustment += value
            if opening:
                late.update(books.accounts[each.account_id].name for each in cash)
            if value:
                stated.append((entry, value))
            months = _months_between(entry.gap_from, entry.gap_to)
            gaps.update(months)
            if not months:
                reasons.add("opening_coverage_starts_after_period")
            continue
        in_transit = any(books.accounts[each.account_id].nature is Nature.IN_TRANSIT for each in cash)
        # The sides that are not cash say where it went. In the base currency they add up to what the cash moved by.
        for other in others:
            account = books.accounts[other.account_id]
            value = -_delta(other, ledger.base_amount(other, books.base) or ZERO)
            native = -_delta(other, other.amount)
            if in_transit and account.type in (AccountType.INCOME, AccountType.EXPENSE):
                spread += value  # what two sides of an exchange differ by is an effect of the rates
                continue
            activity = _activity(account, other, books.standard)
            direction = "Inflow" if native > 0 else "Outflow"
            row = moved.setdefault(
                (activity, account.id, direction),
                {
                    "line_id": f"{activity}-{direction}-{account.id}".lower(),
                    "category": activity,
                    "subcategory": account.name,
                    "description": f"{direction} - {account.name}",
                    "account_id": account.id,
                    "confirmed": account.confirmed,
                    "amount": ZERO,
                    "source_currency": other.currency,
                    "native_amount": ZERO,
                    "entries": [],
                },
            )
            row["amount"] += value
            row["native_amount"] += native
            row["entries"].append((entry, native))

    beginning, ending, effect = opened, ZERO, ZERO
    unconverted: defaultdict[str, list[Decimal]] = defaultdict(lambda: [ZERO, ZERO])  # at the start and at the end
    for currency, amount in opened_unconverted.items():
        unconverted[currency][0] += amount
    for key, amount in until.items():
        currency = key[1]
        if currency in missing:
            unconverted[currency][0] += before[key]
            unconverted[currency][1] += amount
            continue
        at_start, at_end = closing(books, before[key], currency, prior), closing(books, amount, currency, end)
        beginning += at_start
        ending += at_end
        effect += at_end - at_start - booked[key]

    sections = {
        section: sorted(
            (row for row in moved.values() if row["category"] == section),
            key=lambda row: (-abs(row["amount"]), row["line_id"]),
        )
        for section in _SECTIONS
    }
    # A list shows the description of a line and the chart its account: each says the currency where two share it.
    for name in ("description", "subcategory"):
        sections = {section: told_apart(rows, name) for section, rows in sections.items()}
    totals = {section: sum((row["amount"] for row in rows), ZERO) for section, rows in sections.items()}
    classified = sum(totals.values(), ZERO)
    effect += spread
    difference = ending - beginning - (classified + adjustment + effect)
    if missing:
        reasons.add("missing_fx_rate")
    return {
        "start_date": start,
        "end_date": end,
        "currency": books.base,
        **{section.lower(): rows for section, rows in sections.items()},
        # A line as `trace.behind` takes one, of `cash_bridge.opening_stock_adjustment`.
        "stated_balances": {"source_currency": books.base, "native_amount": adjustment, "entries": stated},
        "summary": {
            "operating_activities": totals["Operating"],
            "investing_activities": totals["Investing"],
            "financing_activities": totals["Financing"],
            "net_cash_flow": ending - beginning - adjustment,
            "beginning_cash": beginning,
            "ending_cash": ending,
        },
        "cash_bridge": {
            "classified_activity": classified,
            "fx_effect": effect,
            "opening_stock_adjustment": adjustment,
            "opening_gap_months": sorted(gaps),
            "cash_delta": ending - beginning,
            "discrepancy": difference,
            "reconciles": difference == 0,
        },
        "unconverted_cash": [
            {"currency": currency, "beginning_cash": first, "ending_cash": last}
            for currency, (first, last) in sorted(unconverted.items())
        ],
        "proof_state": "unproven" if reasons else "proven",
        "proof_reasons": sorted(reasons),
        "late_accounts": sorted(late),
        "fx_warnings": missing_rates(books, missing),
    }
