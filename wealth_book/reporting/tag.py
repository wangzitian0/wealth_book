"""One label, with what is under it, three ways: the cash that moved under it in a period (`paid`), what is dated in the
period, paid or not (`incurred`), and what a card still owes of it at the end (`owed`). Money to come in is above zero,
money to go below."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from uuid import UUID

from wealth_book import book, ledger
from wealth_book.ledger import AccountType, Nature
from wealth_book.platform.errors import NotFound
from wealth_book.reporting.books import ZERO, Books, closing, missing_rates, unrated
from wealth_book.reporting.cash_flow import CASH, EXCHANGE, as_received, flow_of
from wealth_book.reporting.settlement import settled, still_owed
from wealth_book.reporting.unexplained import of_entry

# A part of a transaction to the labels of it that are the asked one or under it.
Labels = Callable[[UUID, str | None, str | None], tuple[UUID, ...]]


def _flow(items: dict[tuple, dict]) -> dict:
    found = sorted(items.values(), key=lambda of: (of["day"], of["memo"], str(of["transaction_id"])), reverse=True)
    money_in = sum((of["amount"] for of in found if of["amount"] > 0), ZERO)
    money_out = -sum((of["amount"] for of in found if of["amount"] < 0), ZERO)
    return {"money_in": money_in, "money_out": money_out, "net": money_in - money_out, "items": found}


def _add(items: dict, entry: ledger.Entry, paid_on: date | None, amount: Decimal, labels: tuple[UUID, ...]) -> None:
    item = items.setdefault(
        (entry.id, paid_on),
        {
            "transaction_id": entry.id,
            "day": entry.day,
            "paid_on": paid_on,
            "memo": entry.memo,
            "amount": ZERO,
            "tag_id": labels[0],
            "labels": set(),
        },
    )
    item["amount"] += amount
    item["labels"].update(labels)


def _paid(flow: dict, labels: Labels, unsaid: UUID | None) -> dict[tuple, dict]:
    """`unsaid`: the group, where what is asked for is what has none of its labels."""
    found: dict[tuple, dict] = {}
    for move in flow["moves"]:
        bought = move["bought"]
        if bought and (said := labels(bought.id, move["category"], move["posting"])):
            _add(found, bought, move["paid"].day, move["amount"], said)
        # A card paid for what no record says has no purchase to name: it stands as the payment.
        elif unsaid and not bought:
            _add(found, move["paid"], move["paid"].day, move["amount"], (unsaid,))
    return found


def _paid_on(books: Books, held: list[ledger.Entry]) -> Callable[[ledger.Entry, str | None], date | None]:
    """When the money of a part of a transaction moved: with it, or when the card that it is on was paid. None: owed."""
    days: dict[tuple, date] = {}
    for (part, _, _), debts in settled(books.accounts, held).items():
        for owed in debts:
            if owed.entry:
                key = owed.entry.part, owed.posting
                days[key] = max(days.get(key, part[1]), part[1])
    open_ = {(of.entry.part, of.posting) for _, of in still_owed(books.accounts, held) if of.entry}

    def on(entry: ledger.Entry, posting: str | None) -> date | None:
        if any(books.accounts[line.account_id].nature in CASH for line in entry.lines):
            return entry.day
        return None if (entry.part, posting) in open_ else days.get((entry.part, posting))

    return on


def _incurred(books: Books, start: date, held: list[ledger.Entry], labels: Labels) -> dict[tuple, dict]:
    found: dict[tuple, dict] = {}
    paid_on = _paid_on(books, held)
    missing = unrated(books, held)
    sales = {of.entry.part: of for of in books.holdings.booked.values() if of.gain}
    for entry in held:
        if entry.day < start or of_entry(books, entry):
            continue
        if sale := sales.get(entry.part):
            entry = as_received(entry, sale)
        natures = [books.accounts[line.account_id].nature for line in entry.lines]
        equity = any(books.accounts[line.account_id].type is AccountType.EQUITY for line in entry.lines)
        if Nature.OPENING in natures or equity and not entry.typed:
            continue
        for line, posting in zip(entry.lines, book.postings(entry.lines), strict=True):
            nature = books.accounts[line.account_id].nature
            # The card side of a purchase is how it was paid; a repayment has the labels of what it paid.
            if nature in CASH or nature in EXCHANGE or nature is Nature.CARD:
                continue
            if line.currency in missing or not (said := labels(entry.id, line.category, posting)):
                continue
            amount = -ledger.sign(line, AccountType.ASSET) * ledger.base_amount(line, books.base)
            _add(found, entry, paid_on(entry, posting), amount, said)
    return found


def _owed(books: Books, end: date, held: list[ledger.Entry], labels: Labels) -> dict[tuple, dict]:
    found: dict[tuple, dict] = {}
    missing = unrated(books, held)
    for currency, owed in still_owed(books.accounts, held):
        if owed.entry and currency not in missing and (said := labels(owed.entry.id, owed.category, owed.posting)):
            _add(found, owed.entry, None, -closing(books, owed.amount, currency, end), said)
    return found


def tag_statement(books: Books, tag_id: UUID, start: date, end: date, untagged: bool = False) -> dict:
    """`untagged`: `tag_id` is a group of labels, and what is asked for is what has none of them."""
    tree = books.labels.tree
    if tag_id not in tree.tags or untagged and tree.tags[tag_id].parent_id is not None:
        raise NotFound("There is no such label")
    group = tree.tags[tag_id].group_id
    under = set(tree.below(tag_id))

    def labels(transaction_id: UUID, category: str | None, posting: str | None) -> tuple[UUID, ...]:
        filed = books.labels.of(transaction_id, group, category, posting).tag_ids
        if untagged:
            return () if filed else (tag_id,)
        return tuple(each for each in filed if each in under)

    held = [entry for entry in books.entries if entry.day <= end]
    paid = _paid(flow_of(books, start, end, group), labels, tag_id if untagged else None)
    children = []
    for child in () if untagged else tree.children(tag_id):
        below = set(tree.below(child.id))
        of_it = _flow({key: of for key, of in paid.items() if of["labels"] & below})
        if of_it.pop("items"):
            children.append({"tag_id": child.id, "name": child.name, **of_it})
    return {
        "tag_id": tag_id,
        "path": [] if untagged else tree.path(tag_id),
        "start_date": start,
        "end_date": end,
        "currency": books.base,
        "paid": _flow(paid),
        "incurred": _flow(_incurred(books, start, held, labels)),
        "owed": _flow(_owed(books, end, held, labels)),
        "children": children,
        "fx_warnings": missing_rates(books, unrated(books, held)),
    }
