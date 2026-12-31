"""What the exchange gain of a period is made of: what the rates did to each balance of money and debt in another
currency, to each typed one, and what each exchange of currencies got over or under the rate of its day.

Of a balance, the rates did what it changed by and no entry says: its value at the two ends, less its entries at the
rates of their days, less what no record says of it, which the income statement says at the rate of the end."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import ledger
from wealth_book.ledger import SECURITIES, AccountType, Nature
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import ZERO, Books, closing
from wealth_book.reporting.changes import _by_the_rate
from wealth_book.reporting.income_statement import income_statement
from wealth_book.reporting.unexplained import of_balances, of_statements

_ONE_DAY = timedelta(days=1)
_NOT_MONEY = (*SECURITIES, Nature.RESTRICTED_COMPENSATION)
_EXCHANGE = (Nature.FX_GAIN, Nature.FX_LOSS)
Key = tuple[UUID, str]


def _money(sheet: dict, base: str) -> dict[Key, tuple[Decimal, int]]:
    """Each balance of money or of debt in another currency: its amount, and on which side it is."""
    found: dict[Key, tuple[Decimal, int]] = {}
    for line in (*sheet["assets"], *sheet["liabilities"]):
        if line.get("typed") or line.get("holdings") or line["nature"] in _NOT_MONEY or line["source_currency"] == base:
            continue
        side = -1 if line["type"] is AccountType.LIABILITY else 1
        found[line["account_id"], line["source_currency"]] = line["amount"], side
    return found


def exchange_sources(books: Books, start: date, end: date) -> dict:
    total = income_statement(books, start, end)["exchange_gain"]
    since = min(start - _ONE_DAY if start > date.min else start, end)
    before = _money(balance_sheet(books, since), books.base)
    after = _money(balance_sheet(books, end), books.base)
    moved = [entry for entry in books.entries if since < entry.day <= end]
    unsaid: defaultdict[Key, Decimal] = defaultdict(Decimal)
    for of in (*of_balances(books, moved), *of_statements(books, moved)):
        unsaid[of.account_id, of.currency] += of.amount
    booked: defaultdict[Key, Decimal] = defaultdict(Decimal)  # as a debit, but for what no record says
    items: list[dict] = []
    conversions: list[dict] = []
    for entry in moved:
        explained = all(books.accounts[line.account_id].nature is not Nature.UNEXPLAINED for line in entry.lines)
        got, currency = ZERO, None
        for line in entry.lines:
            debit = ledger.sign(line, AccountType.ASSET) * (ledger.base_amount(line, books.base) or ZERO)
            if explained:
                booked[line.account_id, line.currency] += debit
            if books.accounts[line.account_id].nature in _EXCHANGE:
                got -= debit
            if line.currency != books.base:
                currency = line.currency
        if got:
            conversions.append(
                {
                    "kind": "conversion",
                    "name": entry.memo,
                    "account_id": None,
                    "transaction_id": entry.id,
                    "source_currency": currency or books.base,
                    "amount": got,
                }
            )
    for key in {*before, *after}:
        was, side = before.get(key, (ZERO, None))
        now, way = after.get(key, (ZERO, None))
        side = way or side
        of_it = closing(books, unsaid[key], key[1], end)  # above zero: it came in, or less is owed
        amount = side * (now - was) - booked[key] - of_it
        if amount:
            items.append(
                {
                    "kind": "account",
                    "name": books.accounts[key[0]].name,
                    "account_id": key[0],
                    "transaction_id": None,
                    "source_currency": key[1],
                    "amount": amount,
                }
            )
    typed = {of.name: of.currency for of in books.valuations}
    for (_, name), amount in _by_the_rate(books, since, end).items():
        if amount:
            items.append(
                {
                    "kind": "asset",
                    "name": name,
                    "account_id": None,
                    "transaction_id": None,
                    "source_currency": typed[name],
                    "amount": amount,
                }
            )
    items.sort(key=lambda of: (-abs(of["amount"]), of["name"]))
    items += conversions
    if rest := total - sum((of["amount"] for of in items), ZERO):
        items.append(
            {
                "kind": "other",
                "name": "Rate differences of no one balance",
                "account_id": None,
                "transaction_id": None,
                "source_currency": books.base,
                "amount": rest,
            }
        )
    return {"currency": books.base, "total": total, "items": items}
