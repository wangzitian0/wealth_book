"""Income and spending of a period, each at the rate of its day, month by month too, and what lies between them and net
profit: the change of value and the exchange gain. What no record says is in its own currency, and is said at the rate
of the end. Of one side or of some categories where the person asks: every figure is then of those alone. What a statement does not
add up to is in no income, spending or profit; it is said apart, as net worth moves by it."""

from calendar import monthrange
from collections.abc import Callable, Collection, Iterable
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book.ledger import Account, AccountType, Entry, Nature
from wealth_book.reporting import tree
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import ZERO, Books, by_name, closing, line, missing_rates, rated, sums, unrated
from wealth_book.reporting.changes import value_changes
from wealth_book.reporting.unexplained import Found, of_balances, of_securities, of_statements, per_account

_SIDES = (AccountType.INCOME, AccountType.EXPENSE)
# The exchange differences that the books make are no income and no spending: they are part of the exchange gain.
_EXCHANGE = (Nature.FX_GAIN, Nature.FX_LOSS)
_HALF_CENT = Decimal("0.005")


def _shown(line: dict) -> bool:
    """Whether a line says something: in its own currency, or in that of the report, where the rates of two days can
    leave an amount of money that came and went."""
    return max(abs(line["native_amount"]), abs(line["amount"])) >= _HALF_CENT


def _of_a_line(account: Account) -> bool:
    """Whether what is on an account is on a line of the statement, or of its exchange differences."""
    return account.type in _SIDES and account.nature is not Nature.UNEXPLAINED


def counted_lines(books: Books, entries: Iterable[Entry]) -> dict[UUID, list[dict]]:
    """By entry: what each adds to the lines of income and spending, with the day that it is counted on. An entry
    that is on none, as a transfer, is not among them."""
    found: dict[UUID, list[dict]] = {}
    for entry in entries:
        for (account_id, currency), of in sums(books, [entry]).items():
            account = books.accounts[account_id]
            if _of_a_line(account) and account.nature not in _EXCHANGE and of.native:
                found.setdefault(entry.id, []).append(line(account, currency, of.booked, of) | {"day": entry.day})
    return found


def _totals(income: object, expenses: object, unexplained: object) -> dict:
    return {
        "total_income": income,
        "total_expenses": expenses,
        "unexplained": unexplained,
        "net_income": income - expenses + unexplained,
    }


def _unexplained(books: Books, found: list[Found], end: date) -> list[dict]:
    """What no record says of the days up to one, a line for each account that it is of, at the rate of that day."""
    return [
        {
            "account_id": account_id,
            "name": books.accounts[account_id].name,
            "amount": closing(books, native, currency, end),
            "source_currency": currency,
            "native_amount": native,
            "months": months,
        }
        for account_id, currency, native, months in per_account(books, found)
    ]


def _trends(
    books: Books,
    spans: list[tuple[date, date]],
    held: list,
    found: list[Found],
    missing: set[str],
    asked: Callable[[UUID, str | None], bool],
) -> list[dict]:
    """What was earned and spent in each span of days."""
    trends = []
    for first, last in spans:
        total = dict.fromkeys(_SIDES, ZERO)
        for (account_id, currency), of in sums(books, [each for each in held if first <= each.day <= last]).items():
            explained = books.accounts[account_id].nature not in (Nature.UNEXPLAINED, *_EXCHANGE)
            if explained and asked(account_id, of.category) and currency not in missing:
                total[books.accounts[account_id].type] += of.booked
        in_span = [of for of in found if first <= of.day <= last]
        of_it = sum((each["amount"] for each in _unexplained(books, in_span, last)), ZERO)
        # A total that is of several months is shown in the last one: the span says which it is of.
        several = sorted({month for each in in_span if len(each.months) > 1 for month in each.months})
        of_these = {**_totals(*total.values(), of_it), "unexplained_months": several}
        trends.append({"period_start": first, "period_end": last, **of_these})
    return trends


def _found(books: Books, held: list, start: date, end: date) -> tuple[list[Found], set[str]]:
    """What no record says of a period, and the currencies that have no rate."""
    found = [*of_balances(books, held), *(of for of in of_securities(books, end) if of.day >= start)]
    stated = of_statements(books, held)
    missing = unrated(books, held) | {of.currency for of in [*found, *stated] if not rated(books, of.currency, end)}
    return found, missing


def earned_in(books: Books, spans: list[tuple[date, date]]) -> list[dict]:
    """The `trends` of any spans of days, in order, that together make one period."""
    start, end = spans[0][0], spans[-1][1]
    held = [entry for entry in books.entries if start <= entry.day <= end]
    found, missing = _found(books, held, start, end)

    def a_side(account_id: UUID, _category: str | None) -> bool:
        return books.accounts[account_id].type in _SIDES

    return _trends(books, spans, held, found, missing, a_side)


def earned(books: Books, start: date, end: date, account_type: str | None = None, tags: Collection[str] = ()) -> dict:
    """What was earned and spent, to the operating profit (`net_income`). `account_type` keeps one side, and `tags` the lines of these categories: a category is what a line is tagged
    with. `categories` names all that the period has, whatever is asked for, to choose from."""
    held = [entry for entry in books.entries if start <= entry.day <= end]
    found, missing = _found(books, held, start, end)
    stated = list(of_statements(books, held))
    lines: dict[AccountType, list[dict]] = {side: [] for side in _SIDES}
    exchanged: list[dict] = []
    categories = set[str]()
    wanted = {tag.upper() for tag in tags}

    def asked(account_id: object, category: str | None) -> bool:
        side = books.accounts[account_id].type
        return side in _SIDES and account_type in (None, side) and (not wanted or category in wanted)

    for (account_id, currency), of in sums(books, held).items():
        account = books.accounts[account_id]
        if not _of_a_line(account) or not (of.native or of.booked):
            continue
        if of.category:
            categories.add(of.category)
        if account.nature in _EXCHANGE:
            if currency not in missing:
                exchanged.append({**line(account, currency, of.booked, of), "category": None})
            continue
        if not asked(account_id, of.category):
            continue
        amount = ZERO if currency in missing else of.booked
        lines[account.type].append({**line(account, currency, amount, of), "category": of.category})

    months = sorted({(entry.day.year, entry.day.month) for entry in held})
    spans = [(date(year, month, 1), date(year, month, monthrange(year, month)[1])) for year, month in months]
    unsaid = [] if account_type or wanted else found
    trends = _trends(books, [(first, min(last, end)) for first, last in spans], held, unsaid, missing, asked)

    income, expenses = (sum((each["amount"] for each in of), ZERO) for of in lines.values())
    # It is of no side and has no category, so a statement of one of either leaves it out.
    unexplained = [] if account_type or wanted else _unexplained(books, found, end)
    differences = [] if account_type or wanted else _unexplained(books, stated, end)
    # What rounding leaves of an exchange is in the totals and is no line of its own: it would read 0.00.
    listed = {side: [of for of in lines[side] if _shown(of)] for side in _SIDES}
    nodes = tree.earned(books, [*listed[AccountType.INCOME], *listed[AccountType.EXPENSE]])
    gains = tree.gain_accounts(books)
    return {
        "start_date": start,
        "end_date": end,
        "currency": books.base,
        "nodes": nodes,
        "exchange_lines": by_name([of for of in exchanged if _shown(of)]),
        "income": by_name(listed[AccountType.INCOME]),
        "expenses": by_name(listed[AccountType.EXPENSE]),
        **_totals(income, expenses, sum((each["amount"] for each in unexplained), ZERO)),
        "unexplained_of": unexplained,
        "realized_gain": sum((of["amount"] for of in lines[AccountType.INCOME] if of["account_id"] in gains), ZERO),
        "statement_difference": sum((each["amount"] for each in differences), ZERO),
        "statement_difference_of": differences,
        "fx_warnings": missing_rates(books, missing),
        "trends": trends,
        "categories": sorted(categories),
    }


def income_statement(
    books: Books, start: date, end: date, account_type: str | None = None, tags: Collection[str] = ()
) -> dict:
    """The statement down to net profit, with the other comprehensive income. The exchange gain is what net worth
    changed by that no other figure says: what the rates did, and the exchange differences that are booked. What statements
    do not add up to is one of those figures. A statement
    of one side or of some categories has nothing below the operating profit."""
    found = earned(books, start, end, account_type, tags)
    profit: list[dict] = []
    other: list[dict] = []
    exchange = ZERO
    if account_type or tags:
        found["exchange_lines"] = []
    else:
        since = min(start - timedelta(days=1) if start > date.min else start, end)
        before, after = balance_sheet(books, since), balance_sheet(books, end)
        profit, other, recorded = value_changes(books, before, after)
        added = after["total_equity"] - before["total_equity"] + recorded
        valued = sum((each["amount"] for each in [*profit, *other]), ZERO)
        moved = after["net_assets"] - before["net_assets"]
        exchange = moved - found["net_income"] - valued - added - found["statement_difference"]
    fair = sum((each["amount"] for each in profit), ZERO)
    return found | {
        "fair_value_lines": profit,
        "fair_value_change": fair,
        "exchange_gain": exchange,
        "net_profit": found["net_income"] + fair + exchange,
        "comprehensive_lines": other,
        "other_comprehensive_income": sum((each["amount"] for each in other), ZERO),
    }
