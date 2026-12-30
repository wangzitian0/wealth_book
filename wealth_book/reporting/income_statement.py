"""Income and spending of a period, at the mean rate of the period, and month by month at the mean of each month.
Of one side or of some categories where the person asks: every figure is then of those alone."""

from calendar import monthrange
from collections.abc import Collection
from datetime import date
from decimal import Decimal

from wealth_book.ledger import AccountType
from wealth_book.reporting.books import ZERO, Books, average, by_name, line, missing_rates, sums, unrated

_SIDES = (AccountType.INCOME, AccountType.EXPENSE)
_HALF_CENT = Decimal("0.005")


def _totals(income: object, expenses: object) -> dict:
    return {"total_income": income, "total_expenses": expenses, "net_income": income - expenses}


def income_statement(
    books: Books, start: date, end: date, account_type: str | None = None, tags: Collection[str] = ()
) -> dict:
    """`account_type` keeps one side, and `tags` the lines of these categories: a category is what a line is tagged
    with. `categories` names all that the period has, whatever is asked for, to choose from."""
    held = [entry for entry in books.entries if start <= entry.day <= end]
    missing = unrated(books, held)
    lines: dict[AccountType, list[dict]] = {side: [] for side in _SIDES}
    stood_in, categories = set[str](), set[str]()
    wanted = {tag.upper() for tag in tags}

    def asked(account_id: object, category: str | None) -> bool:
        side = books.accounts[account_id].type
        return side in _SIDES and account_type in (None, side) and (not wanted or category in wanted)

    for (account_id, currency), of in sums(books, held).items():
        account = books.accounts[account_id]
        if account.type not in _SIDES or not of.native:
            continue
        if of.category:
            categories.add(of.category)
        if not asked(account_id, of.category):
            continue
        amount = ZERO
        if currency not in missing:
            amount, no_mean = average(books, of.native, currency, start, end)
            if no_mean:
                stood_in.add(currency)
        lines[account.type].append({**line(account, currency, amount, of), "category": of.category})

    trends = []
    for year, month in sorted({(entry.day.year, entry.day.month) for entry in held}):
        first, last = date(year, month, 1), date(year, month, monthrange(year, month)[1])
        total = dict.fromkeys(_SIDES, ZERO)
        of_month = [entry for entry in held if first <= entry.day <= last]
        for (account_id, currency), of in sums(books, of_month).items():
            if asked(account_id, of.category) and currency not in missing:
                total[books.accounts[account_id].type] += average(books, of.native, currency, first, last)[0]
        trends.append({"period_start": first, "period_end": min(last, end), **_totals(*total.values())})

    income, expenses = (sum((each["amount"] for each in of), ZERO) for of in lines.values())
    # What rounding leaves of an exchange is in the totals and is no line of its own: it would read 0.00.
    listed = {side: [of for of in lines[side] if abs(of["native_amount"]) >= _HALF_CENT] for side in _SIDES}
    fallbacks = [
        {
            "type": "average_rate_fallback",
            "base_currency": currency,
            "quote_currency": books.base,
            "message": f"No exchange rate from {currency} to {books.base} inside the period: that of its end was used.",
        }
        for currency in sorted(stood_in)
    ]
    return {
        "start_date": start,
        "end_date": end,
        "currency": books.base,
        "income": by_name(listed[AccountType.INCOME]),
        "expenses": by_name(listed[AccountType.EXPENSE]),
        **_totals(income, expenses),
        "fx_warnings": missing_rates(books, missing) + fallbacks,
        "trends": trends,
        "categories": sorted(categories),
    }
