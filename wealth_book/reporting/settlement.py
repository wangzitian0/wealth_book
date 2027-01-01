"""What a repayment of a card paid: the debt on the card, oldest first. It is worked out when read and not stored.

A refund pays off its own purchase first: that of the same seller, as the two lines name it. What was owed before the first file, and what is paid before it is owed, has
no purchase behind it.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from uuid import UUID

from wealth_book import book, ledger
from wealth_book.book import payer
from wealth_book.ledger import AccountType, Direction, Nature
from wealth_book.money import to_money
from wealth_book.reporting.unstated import UNSTATED


@dataclass(frozen=True)
class Owed:
    """A part of the debt of a card: what made it, and how much of it, in the card's currency."""

    entry: ledger.Entry | None  # the purchase; None: none is known
    category: str | None
    account_id: UUID | None  # what the purchase was booked to
    amount: Decimal
    posting: str | None = None  # which posting of a split purchase it is, as `book.postings` names it


Part = tuple[UUID, date, UUID]  # `ledger.Entry.part`: a transaction, on one day
Key = tuple[Part, UUID, str]  # an entry that pays, the card, and the currency of the debt


@dataclass(frozen=True)
class Settled:
    """One side of a payment, as a transaction shows it: what it paid, or what paid for it."""

    transaction_id: UUID | None  # None: no purchase is known
    day: date | None
    memo: str
    amount: Decimal
    currency: str


@dataclass
class _Card:
    """The debt on one card in one currency, and what was paid before it was owed."""

    open: list[Owed]  # the oldest first
    ahead: list[tuple[Key, Decimal]]  # payments that no debt has met yet


def _moves(entry: ledger.Entry, cards: set[UUID]) -> dict[tuple[UUID, str], Decimal]:
    """What the entry adds to the debt of each card, below zero where it pays it down."""
    found: dict[tuple[UUID, str], Decimal] = defaultdict(Decimal)
    for line in entry.lines:
        if line.account_id in cards:
            found[line.account_id, line.currency] -= ledger.sign(line, AccountType.ASSET) * line.amount
    return found


def _made(entry: ledger.Entry, card: UUID, amount: Decimal, accounts: Mapping[UUID, ledger.Account]) -> list[Owed]:
    """The parts of a new debt, by what each was booked to."""
    others = [
        (line, posting)
        for line, posting in zip(entry.lines, book.postings(entry.lines), strict=True)
        if line.account_id != card and line.direction is Direction.DEBIT
    ]
    whole = sum((line.amount for line, _ in others), Decimal(0))
    if not whole:
        return [Owed(None, None, None, amount)]
    found, left = [], amount
    for number, (line, posting) in enumerate(others, 1):
        part = left if number == len(others) else min(left, to_money(amount * line.amount / whole))
        left -= part
        # A balance that a file states, or that no record explains, says nothing was bought.
        of = accounts[line.account_id]
        known = None if of.type is AccountType.EQUITY or of.nature is Nature.UNEXPLAINED else entry
        found.append(Owed(known, line.category if known else None, line.account_id, part, posting))
    return [of for of in found if of.amount]


def _refunded(entry: ledger.Entry, card: UUID, accounts: Mapping[UUID, ledger.Account]) -> set[UUID]:
    """The accounts of spending that the money comes back from."""
    return {
        line.account_id
        for line in entry.lines
        if line.account_id != card
        and line.direction is Direction.CREDIT
        and accounts[line.account_id].type is AccountType.EXPENSE
    }


def _same_seller(owed: Owed, refund: str) -> bool:
    """Whether the line of a purchase and that of a refund name one seller: the words of one stand in the other."""
    if owed.entry is None or not refund:
        return False
    bought, given = f" {payer(owed.entry.memo)} ", f" {refund} "
    return bought in given or given in bought


def _pay(of: _Card, amount: Decimal, refunded: set[UUID], seller: str) -> tuple[list[Owed], Decimal]:
    """Pay debt off: what a refund is of first, then the oldest. A refund is of what its seller sold, else of what was
    booked to the same spending; of these the same amount before any other, and the latest before an older one. Returns
    what was paid and what is left over."""
    theirs = {at for at, owed in enumerate(of.open) if _same_seller(owed, seller)}
    own = [at for at, owed in enumerate(of.open) if at in theirs or owed.account_id in refunded]
    own.sort(key=lambda at: (at not in theirs, of.open[at].amount != amount, -at))
    order = [*own, *(at for at in range(len(of.open)) if at not in own)]
    paid, left = [], dict(enumerate(of.open))
    for at in order:
        if not amount:
            break
        owed = left[at]
        part = min(owed.amount, amount)
        amount -= part
        paid.append(replace(owed, amount=part))
        left[at] = replace(owed, amount=owed.amount - part)
    of.open = [owed for owed in left.values() if owed.amount]
    return paid, amount


def settled(accounts: Mapping[UUID, ledger.Account], entries: Sequence[ledger.Entry]) -> dict[Key, list[Owed]]:
    """For each entry that pays a card down: the debt that it paid. `entries` are all of the books up to a day, in the
    order of their days."""
    return _walk(accounts, entries)[0]


def still_owed(accounts: Mapping[UUID, ledger.Account], entries: Sequence[ledger.Entry]) -> list[tuple[str, Owed]]:
    """Of each part of the debt of a card that is not paid at the end of `entries`: its currency and what made it."""
    cards = _walk(accounts, entries)[1]
    return [(currency, owed) for (_, currency), of in cards.items() for owed in of.open]


def _walk(
    accounts: Mapping[UUID, ledger.Account], entries: Sequence[ledger.Entry]
) -> tuple[dict[Key, list[Owed]], dict[tuple[UUID, str], _Card]]:
    cards = {account.id for account in accounts.values() if account.nature is Nature.CARD}
    # What stands in for a balance that is not known is no purchase and no payment.
    moves = [(entry, _moves(entry, cards)) for entry in entries if entry.source_id != UNSTATED]
    # Of one day, what is bought is owed before what is paid.
    moves.sort(key=lambda each: (each[0].day, sum(each[1].values()) < 0))
    of_cards: dict[tuple[UUID, str], _Card] = defaultdict(lambda: _Card([], []))
    found: dict[Key, list[Owed]] = defaultdict(list)
    for entry, of_entry in moves:
        for (card, currency), amount in of_entry.items():
            of = of_cards[card, currency]
            if amount > 0:
                for owed in _made(entry, card, amount, accounts):
                    while of.ahead and owed.amount:
                        key, waiting = of.ahead[0]
                        part = min(waiting, owed.amount)
                        found[key].append(replace(owed, amount=part))
                        owed = replace(owed, amount=owed.amount - part)
                        of.ahead[0] = (key, waiting - part)
                        if not of.ahead[0][1]:
                            of.ahead.pop(0)
                    if owed.amount:
                        of.open.append(owed)
            elif amount < 0:
                refunded = _refunded(entry, card, accounts)
                paid, over = _pay(of, -amount, refunded, payer(entry.memo) if refunded else "")
                found[entry.part, card, currency] += paid
                if over:
                    of.ahead.append(((entry.part, card, currency), over))
    for of in of_cards.values():
        for key, amount in of.ahead:
            found[key].append(Owed(None, None, None, amount))
    return dict(found), of_cards


async def of_transaction(user_id: UUID, transaction_id: UUID) -> tuple[list[Settled], list[Settled]]:
    """What a transaction paid of the debt of a card, and what paid for it, each by the other transaction."""
    accounts = {account.id: account for account in await ledger.accounts(user_id)}
    it = await ledger.transaction(user_id, transaction_id)
    if not any(accounts[line.account_id].nature is Nature.CARD for part in it.parts for line in part.lines):
        return [], []
    _, entries = await ledger.journal(user_id, until=date.max)
    paid: dict[tuple, Decimal] = defaultdict(Decimal)  # by the other transaction and the currency
    paid_by: dict[tuple, Decimal] = defaultdict(Decimal)
    of_id: dict[UUID, ledger.Entry] = {}
    for entry in entries:
        of_id.setdefault(entry.id, entry)
    for (part, _, currency), debts in settled(accounts, entries).items():
        for owed in debts:
            bought = owed.entry.id if owed.entry else None
            if part[0] == transaction_id:
                paid[bought, currency] += owed.amount
            if bought == transaction_id:
                paid_by[part[0], currency] += owed.amount

    def shown(found: Mapping[tuple, Decimal]) -> list[Settled]:
        of = [
            Settled(other, of_id[other].day if other else None, of_id[other].memo if other else "", amount, currency)
            for (other, currency), amount in found.items()
        ]
        return sorted(of, key=lambda each: (each.day or date.min, each.memo))

    return shown(paid), shown(paid_by)


async def repayments(user_id: UUID) -> dict[UUID, tuple[int, bool]]:
    """Of each transaction that pays a card from a bank account: how many purchases it paid, and whether a part of it
    paid what no record says was bought."""
    accounts = {account.id: account for account in await ledger.accounts(user_id)}
    _, entries = await ledger.journal(user_id, until=date.max)
    from_bank = {
        entry.part for entry in entries if any(accounts[line.account_id].nature is Nature.BANK for line in entry.lines)
    }
    bought: dict[UUID, set[UUID]] = defaultdict(set)
    unknown: set[UUID] = set()
    for (part, _, _), debts in settled(accounts, entries).items():
        if part not in from_bank:
            continue
        for owed in debts:
            if owed.entry:
                bought[part[0]].add(owed.entry.id)
            else:
                unknown.add(part[0])
    return {of: (len(bought.get(of, ())), of in unknown) for of in {*bought, *unknown}}
