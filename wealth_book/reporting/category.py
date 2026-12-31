"""All that one category of the income statement came to: the lines of its entries, of every account and currency. A
category is a node of the statement's tree, so what stands under it is of it too. Each entry is at the rate of its day,
as the statement takes it."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from uuid import UUID

from wealth_book import book, ledger
from wealth_book.ledger import AccountType, Nature
from wealth_book.platform.errors import NotFound
from wealth_book.reporting import tree
from wealth_book.reporting.books import ZERO, Books, closing
from wealth_book.reporting.unsaid import found_in

# What no record says is no category of a line: it is asked for under these two names.
UNEXPLAINED = {"UNEXPLAINED": False, "UNEXPLAINED_ON_STATEMENTS": True}
_SIDES = (AccountType.INCOME, AccountType.EXPENSE)
_NOT_EARNED = (Nature.UNEXPLAINED, Nature.FX_GAIN, Nature.FX_LOSS)


def _unsaid(books: Books, user_id: UUID, start: date, end: date, on_statement: bool) -> list[dict]:
    held = [entry for entry in books.entries if start <= entry.day <= end]
    native: defaultdict[tuple[UUID, str], Decimal] = defaultdict(Decimal)
    months: defaultdict[tuple[UUID, str], set[str]] = defaultdict(set)
    for of, on in found_in(books, user_id, held, start, end):
        if on == on_statement:
            native[of.account_id, of.currency] += of.amount
            months[of.account_id, of.currency] |= set(of.months or (f"{of.day:%Y-%m}",))
    return [
        {
            "account_id": account_id,
            "name": books.accounts[account_id].name,
            "months": sorted(months[account_id, currency]),
            "source_currency": currency,
            "native_amount": amount,
            "amount": closing(books, amount, currency, end),
        }
        for (account_id, currency), amount in sorted(
            native.items(), key=lambda of: (books.accounts[of[0][0]].name, of[0][1])
        )
        if amount
    ]


def _known(books: Books, category: str) -> bool:
    return (
        category in {*UNEXPLAINED, *book.SIDES.values(), *book.UPPER}
        or category in {of.value for of in book.Category}
        or category in {of.ref for of in books.nodes}
    )


def category_statement(books: Books, user_id: UUID, category: str, start: date, end: date) -> dict:
    if not _known(books, category):
        raise NotFound("The income statement has no such category")
    items: list[dict] = []
    unexplained: list[dict] = []
    if category in UNEXPLAINED:
        unexplained = _unsaid(books, user_id, start, end, UNEXPLAINED[category])
    else:
        found: dict[tuple, dict] = {}
        for entry in books.entries:
            if not start <= entry.day <= end:
                continue
            for line in entry.lines:
                account = books.accounts[line.account_id]
                if account.type not in _SIDES or account.nature in _NOT_EARNED:
                    continue
                side = ledger.sign(line, account.type)
                of = found.setdefault(
                    (entry.part, line.account_id, line.currency, account.category),
                    {
                        "transaction_id": entry.id,
                        "day": entry.day,
                        "memo": entry.memo,
                        "account_id": line.account_id,
                        "type": account.type,
                        "category": account.category,
                        "source_currency": line.currency,
                        "native_amount": ZERO,
                        "rate": None if line.currency == books.base else line.rate,
                        "amount": ZERO,
                    },
                )
                of["native_amount"] += side * line.amount
                of["amount"] += side * (ledger.base_amount(line, books.base) or ZERO)
        lines = list(found.values())
        nodes = {of["key"]: of["parent"] for of in tree.earned(books, lines)}

        def under(line: dict) -> bool:
            at = line["node"]
            while at and at != category:
                at = nodes.get(at)
            return at == category or line["category"] == category

        items = sorted((of for of in lines if under(of)), key=lambda of: (of["day"], of["memo"]), reverse=True)
    return {
        "category": category,
        "currency": books.base,
        "total": sum((of["amount"] for of in (*items, *unexplained)), ZERO),
        "items": items,
        "unexplained": unexplained,
    }
