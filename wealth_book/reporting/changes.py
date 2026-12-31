"""What net worth changed by between two days with no record of money: what things are worth changed, and what a person
owned before was recorded."""

from datetime import date
from decimal import Decimal

from wealth_book import pricing
from wealth_book.ledger import AccountType
from wealth_book.reporting.books import ZERO, Books, closing
from wealth_book.reporting.holdings import valuation
from wealth_book.reporting.typed_values import out_of_reach, repaid, typed_over, typed_values

# The typed things whose change of value is profit: stock of any form, and a property that is let. The change of any
# other, as of a home of one's own or of a car, is other comprehensive income.
_IN_PROFIT = (pricing.Kind.ESOP, pricing.Kind.RSU, pricing.Kind.STOCK_OPTIONS, pricing.Kind.LET_PROPERTY_VALUE)

Thing = tuple[pricing.Kind | None, str]
# What the typed loan balances have taken off and money paid (`repaid`): it goes against what their change adds.
_REPAID: Thing = (None, "Loan repayments in typed balances")


def _typed(books: Books, day: date, include_restricted: bool) -> tuple[dict[Thing, Decimal], set[Thing]]:
    """What each typed thing that the balance sheet of this day has adds to net worth, over what was booked of it. And
    which of them were booked before: added things, whose typed value stands in the place of what was added."""
    typed = typed_values(books, day)
    lines, left_out = typed.lines, []
    if not include_restricted:
        sides = [[line for line in lines if line["type"] is of] for of in (AccountType.ASSET, AccountType.LIABILITY)]
        left_out = [line["typed"] for side in out_of_reach(*sides) for line in side]
        lines = [line for line in lines if line["typed"] not in left_out]
    found: dict[Thing, Decimal] = {
        (line["typed"].kind, line["typed"].name): line["amount"] * (1 if line["type"] is AccountType.ASSET else -1)
        for line in lines
    }
    booked: set[Thing] = set()
    for (account_id, _), over in typed_over(books, typed.replaces).items():
        value = typed.replaces[account_id]
        if value not in left_out:
            thing = (value.kind, value.name)
            found[thing] = found.get(thing, ZERO) - over.booked
            booked.add(thing)
    if paid_off := sum((of.booked for of in repaid(books, day).values()), ZERO):
        found[_REPAID] = paid_off
    return found, booked


def recorded_now(books: Books, after: date, until: date, include_restricted: bool) -> tuple[Decimal, dict]:
    """What a person owned before and that is recorded after `after`: what the first list of a broker shows over what
    the books had paid for it, and the first value that was typed of each thing. None of it is a gain."""
    brokers, total = {}, ZERO
    for listed in sorted(books.holdings.lists, key=lambda of: of.on):
        brokers.setdefault(listed.holder.id, (listed.on, listed.holder))
    for day, holder in brokers.values():
        if after < day <= until:
            found, own = valuation(books, day), set(holder.account_ids.values())
            total += sum((line["amount"] for line in found.lines if line["account_id"] in own), ZERO)
            total -= sum((paid.booked for (account_id, _), paid in found.replaced.items() if account_id in own), ZERO)
    first: dict[Thing, date] = {}
    for typed in sorted(books.valuations, key=lambda of: of.day):
        first.setdefault((typed.kind, typed.name), typed.day)
        if typed.kind is pricing.Kind.MORTGAGE_BALANCE:
            first.setdefault(_REPAID, typed.day)
    things = {}
    for thing, day in first.items():
        if after < day <= until:
            found, booked = _typed(books, day, include_restricted)
            if thing in found and thing not in booked:  # a thing that was added was recorded then
                things[thing] = found[thing]
    return total, things


def _by_the_rate(books: Books, since: date, until: date) -> dict[Thing, Decimal]:
    """Of money that is owed or to come, typed in another currency: what the rate alone did between two days."""
    found = {}
    for of in pricing.latest_valuations(books.valuations, since):
        owed = pricing.KINDS[of.kind].liquidity is pricing.Liquidity.LIABILITY
        if owed or of.kind is pricing.Kind.TAX_REFUND:
            moved = closing(books, of.value, of.currency, until) - closing(books, of.value, of.currency, since)
            found[of.kind, of.name] = -moved if owed else moved
    return found


def value_changes(books: Books, before: dict, after: dict) -> tuple[list[dict], list[dict], Decimal]:
    """Between two balance sheets: the changes of value that are profit, those that are other comprehensive income, one
    line for each thing, and what was recorded in between. What the rate did to typed money and debts is in neither: it
    is exchange gain or loss, as of money in an account."""
    since, until, restricted = before["as_of_date"], after["as_of_date"], after["include_restricted"]
    brokers, things = recorded_now(books, since, until, restricted)
    profit: list[dict] = []
    other: list[dict] = []
    if change := after["investment_gain_loss"] - before["investment_gain_loss"] - brokers:
        profit.append({"key": "securities", "name": "Securities", "kind": None, "amount": change})
    was, now = (_typed(books, day, restricted)[0] for day in (since, until))
    by_rate = _by_the_rate(books, since, until)
    for thing in sorted({*was, *now}, key=lambda of: (of[1].lower(), of[0] or "")):
        of_rate = by_rate.get(thing, ZERO) if thing in was else ZERO
        if change := now.get(thing, ZERO) - was.get(thing, ZERO) - things.get(thing, ZERO) - of_rate:
            kind, name = thing
            line = {"key": f"{kind or 'repaid'} {name}", "name": name, "kind": kind, "amount": change}
            (profit if kind in _IN_PROFIT else other).append(line)
    return profit, other, brokers + sum(things.values(), ZERO)
