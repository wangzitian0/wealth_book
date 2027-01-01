"""The things that a person has beside their money, each once, with what it is worth at the end of a day; and of one of
them what it was worth over time, its prices and the records that say so. The figures are those of the lines of the
balance sheet and of the holdings, so no page adds anything up.
"""

from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import ledger, portfolio, pricing
from wealth_book.ledger import AccountType, Nature
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import ZERO, Books
from wealth_book.reporting.holdings import holdings
from wealth_book.reporting.unstated import UNSTATED

_HOMES = (Nature.PROPERTY, Nature.INVESTMENT_PROPERTY)
_HOME_VALUES = (pricing.Kind.PROPERTY_VALUE, pricing.Kind.LET_PROPERTY_VALUE)
# The accounts that are a thing of their own, not money, by what one is that no person said the kind of.
_KIND_OF = {
    Nature.PROPERTY: "property",
    Nature.INVESTMENT_PROPERTY: "property",
    Nature.RECEIVABLE: "money_lent",
    Nature.OTHER_ASSET: "other",
}
# The order on a page: what is added by hand as the pages offer it, then what only a typed value says.
_KINDS = ("stock", "fund", "property", "car", "gold", "wealth_product", "money_lent", "other", *pricing.Kind)
# Of these the amount is all there is: no units and no price.
MONEY_KINDS = ("wealth_product", "money_lent")
_PRICE_SOURCE = {"list": "statement", "typed": "typed", "fetched": "fetched"}


@dataclass(frozen=True)
class Records:
    """What the books do not say of a record: the caller knows the payments and what waits."""

    matched: Collection[UUID] = frozenset()  # the typed entries that a line of a statement is
    paid: Collection[UUID] = frozenset()  # the trades that a movement of the books is the payment of
    open: Collection[UUID] = frozenset()  # the trades that are still to reconcile
    had: Collection[UUID] = frozenset()  # the trades of what was had already
    payments: Mapping[UUID, UUID] = field(default_factory=dict)  # by trade: the entry that is its payment
    # The entries that are not counted until the person answers: (entry, day, account, debit, amount, currency).
    waiting: Collection[tuple[UUID, date, UUID, bool, Decimal, str]] = ()


def _home_kind(kind: str) -> bool:
    return kind == "property" or kind in _HOME_VALUES


def _row(books: Books, day: date, **of) -> dict:
    currency = of["source_currency"]
    priced = None if currency == books.base else pricing.close_before(books.rates.get(currency), day)
    rate_day, rate = priced or (None, None)
    group = {"property": "property", "fund": "funds", "stock": "stocks"}.get(of["kind"], "other")
    said = {"custom_kind_id": None, "kind_name": None, "unit": None} | {
        "symbol": None,
        "units": None,
        "price": None,
        "price_day": None,
        "price_source": None,
        "account_id": None,
    }
    return said | {"group": group, "owed": False, "let": None, "rate": rate, "rate_day": rate_day} | of


def _units(books: Books, day: date, account_id: UUID) -> Decimal | None:
    """The units of a thing that its account holds at the end of a day. None where a movement of it keeps none."""
    found, moved = ZERO, False
    for entry in books.entries:
        for line in entry.lines if entry.day <= day else ():
            if line.account_id != account_id:
                continue
            if entry.id not in books.units:
                return None
            moved = True
            found += ledger.sign(line, AccountType.ASSET) * books.units[entry.id]
    return found if moved else None


def _thing(
    books: Books,
    day: date,
    said: Mapping[UUID, str],
    own: Mapping[str, portfolio.AssetKind],
    account=None,
    typed=None,
) -> dict:
    """One thing: by its account where a person added it as one, else by the kind and name of its typed values."""
    nature = account.nature if account else None
    value_of = typed.kind if typed else None
    kind = (said.get(account.id) or _KIND_OF[nature]) if account else None
    if not kind:
        kind = "property" if value_of in _HOME_VALUES else "other" if value_of is pricing.Kind.OTHER_ASSET else value_of
    of_own = own.get(str(kind))
    if of_own:
        kind = "other"
    let = None
    if nature in _HOMES or value_of in _HOME_VALUES:
        let = nature is Nature.INVESTMENT_PROPERTY if account else value_of is pricing.Kind.LET_PROPERTY_VALUE
    owed = value_of is not None and pricing.KINDS[value_of].liquidity is pricing.Liquidity.LIABILITY
    return _row(
        books,
        day,
        kind=str(kind),
        name=account.name if account else typed.name,
        source_currency=typed.currency if typed else account.currency,
        native_amount=ZERO,  # None where it has money in more than one currency
        amount=ZERO,
        account_id=account.id if account else None,
        owed=owed,
        let=let,
        price_day=typed.day if typed else None,
        price_source="typed" if typed else "added" if account.id in said else "statement",
        units=None if account is None or str(kind) in MONEY_KINDS else _units(books, day, account.id),
        custom_kind_id=of_own.id if of_own else None,
        kind_name=of_own.name if of_own else None,
        unit=of_own.unit if of_own else None,
    )


def _securities(books: Books, day: date) -> list[dict]:
    """What is held of each security, in all accounts together. It is a fund where a person said so of a trade of it,
    or a list of it is of an account of funds."""
    of_security: defaultdict[tuple[str, str], list[dict]] = defaultdict(list)
    for of in holdings(books, day)["holdings"]:
        of_security[(of["symbol"] or of["name"]).upper(), of["currency"]].append(of)
    funds = {of.symbol.upper() for of in books.holdings.trades if of.kind == "fund"}

    def total(of: list[dict], name: str) -> Decimal | None:
        return None if any(one[name] is None for one in of) else sum((one[name] for one in of), ZERO)

    found = []
    for (symbol, currency), of in sorted(of_security.items()):
        newest = max(of, key=lambda one: one["price_date"])
        holders = [books.accounts.get(one["account_id"]) for one in of]
        fund = symbol in funds or any(one and one.nature is Nature.FUND for one in holders)
        found.append(
            _row(
                books,
                day,
                kind="fund" if fund else "stock",
                symbol=newest["symbol"] or newest["name"],
                name=newest["name"] or newest["symbol"],
                source_currency=currency,
                native_amount=total(of, "value"),
                amount=total(of, "amount"),
                units=total(of, "units"),
                price=newest["price"],
                price_day=newest["price_date"],
                price_source=_PRICE_SOURCE[newest["price_source"]],
            )
        )
    return found


def assets(
    books: Books, day: date, said: Mapping[UUID, str], own: Mapping[str, portfolio.AssetKind] | None = None
) -> list[dict]:
    """The things of a day. `said`: by account of a thing that a person added, what they said it is: a kind of
    `POST /assets`, or the id of a kind of `own`."""
    own = own or {}
    sheet = balance_sheet(books, day)
    found: dict = {}
    for line in [*sheet["assets"], *sheet["liabilities"]]:
        typed = line.get("typed")
        account = None if "holdings" in line else books.accounts.get(line["account_id"])
        if not typed and (account is None or account.nature not in _KIND_OF):
            continue
        key = account.id if account else (typed.kind, typed.name)
        if key not in found:
            found[key] = _thing(books, day, said, own, account=account, typed=typed)
        item = found[key]
        item["amount"] += line["amount"]
        other = line["source_currency"] != item["source_currency"]
        native = item["native_amount"]
        item["native_amount"] = None if other or native is None else native + line["native_amount"]
    # What is there with nothing on it: paid back, sold, gone, or waiting for the statement line that paid it.
    for account_id in said:
        account = books.accounts.get(account_id)
        if account and account.nature in _KIND_OF and account.active is not False and account_id not in found:
            found[account_id] = _thing(books, day, said, own, account=account)
    for of in pricing.latest_valuations(books.valuations, day):
        if not of.value and not any(item["name"].casefold() == of.name.casefold() for item in found.values()):
            found[of.kind, of.name] = _thing(books, day, said, own, typed=of)
    items = [*_securities(books, day), *found.values()]
    return sorted(items, key=lambda of: (of["owed"], _KINDS.index(of["kind"]), of["name"].lower()))


def _record(day: date, origin: str, **of) -> dict:
    empty = dict.fromkeys(("side", "units", "price", "native_amount", "source_currency"))
    empty |= dict.fromkeys(("trade_id", "transaction_id", "file_id", "valuation_id"))
    return empty | {"day": day, "origin": origin} | of


def to_price(found: Decimal) -> Decimal:
    return found.quantize(Decimal("0.00000001")).normalize() + 0


def _records(books: Books, day: date, item: dict, known: Records) -> list[dict]:
    """What says the worth of a thing that is no security, the newest first: each entry of its account, what waits to
    be counted on it, and each value typed of it."""
    found = []
    account_id = item["account_id"]
    for entry in books.entries if account_id else ():
        of_it = [line for line in entry.lines if line.account_id == account_id]
        if entry.day > day or not of_it or entry.source_id == UNSTATED:
            continue
        amount = sum((ledger.sign(line, AccountType.ASSET) * line.amount for line in of_it), ZERO)
        sale = books.thing_sales.get(entry.id)
        if sale:  # the record says what it brought, not what that had cost
            amount -= sale.gain
        apart = {account_id, sale.account_id if sale else None}
        others = [books.accounts[line.account_id] for line in entry.lines if line.account_id not in apart]
        if any(of.nature is Nature.OPENING for of in others):
            origin = "opening"
        elif not entry.typed:
            origin = "statement"
        elif entry.id in known.matched:
            origin = "matched"
        else:  # of an account with no statements, such as cash in hand, there is nothing to match it with
            origin = "to_match" if any(of.id not in books.opened for of in others) else "typed"
        units = books.units.get(entry.id)
        found.append(
            _record(
                entry.day,
                origin,
                units=units,
                price=to_price(abs(amount) / units) if units else None,
                side="BUY" if amount > 0 else "SELL",
                native_amount=abs(amount),
                source_currency=of_it[0].currency,
                transaction_id=entry.id,
            )
        )
    for entry_id, on, account, debit, amount, currency in known.waiting:
        if account == account_id:
            found.append(
                _record(
                    on,
                    "to_match",
                    side="BUY" if debit else "SELL",
                    native_amount=amount,
                    source_currency=currency,
                    transaction_id=entry_id,
                )
            )
    for of in books.valuations:
        same = of.name.casefold() == item["name"].casefold() and of.day <= day
        if account_id:
            same = same and (
                of.kind in _HOME_VALUES if item["let"] is not None else of.kind is pricing.Kind.OTHER_ASSET
            )
        else:
            same = same and (of.kind == item["kind"] or (item["let"] is not None and of.kind in _HOME_VALUES))
        if same:
            found.append(
                _record(of.day, "typed", native_amount=of.value, source_currency=of.currency, valuation_id=of.id)
            )
    return sorted(found, key=lambda of: (of["day"], of["valuation_id"] is not None), reverse=True)


def _symbol(of) -> str:
    return (of.symbol or of.name).upper()


def _security_records(books: Books, day: date, symbol: str, known: Records) -> list[dict]:
    """The lists that show a security and the trades that were typed of it, the newest first."""
    found = []
    for listed in books.holdings.lists:
        for of in listed.holdings:
            if _symbol(of) == symbol and listed.on <= day:
                found.append(
                    _record(
                        listed.on,
                        "statement",
                        units=of.units,
                        price=of.price,
                        native_amount=pricing.printed_value(of.value, of.units, of.price),
                        source_currency=of.currency,
                        file_id=listed.file_id,
                    )
                )
    for of in books.holdings.trades:
        if of.symbol.upper() != symbol or of.day > day:
            continue
        if of.id in known.had:
            origin = "opening"
        elif of.id in known.open:
            origin = "to_match"
        else:
            origin = "matched" if of.id in known.paid else "typed"
        found.append(
            _record(
                of.day,
                origin,
                side=of.side,
                units=of.units,
                price=of.price,
                native_amount=of.amount,
                source_currency=of.currency,
                trade_id=of.id,
                transaction_id=known.payments.get(of.id),
            )
        )
    return sorted(found, key=lambda of: of["day"], reverse=True)


def _prices(books: Books, day: date, symbol: str) -> list[dict]:
    """Every price of a security that a statement prints, a person typed, the market said or a trade was done at, the
    newest first."""
    found = [
        {"day": of.day, "price": of.price, "currency": of.currency, "source": "typed" if of.stated else "fetched"}
        for of in books.holdings.prices
        if of.symbol == symbol
    ]
    found += [
        {"day": listed.on, "price": of.price, "currency": of.currency, "source": "statement"}
        for listed in books.holdings.lists
        for of in listed.holdings
        if _symbol(of) == symbol and of.price
    ]
    found += [
        {"day": of.day, "price": of.price, "currency": of.currency, "source": "trade"}
        for of in books.holdings.trades
        if of.symbol.upper() == symbol and of.price_stated
    ]
    return sorted((of for of in found if of["day"] <= day), key=lambda of: of["day"], reverse=True)


def _days(books: Books, day: date, symbol: str | None, records: list[dict]) -> list[date]:
    """The days on which the worth or the units of a thing can change, with the day before the first of them."""
    changed = {of["day"] for of in records if of["day"] <= day}
    if changed and symbol:
        first = min(changed)
        # A day is priced by the last close before it, so a price changes the worth from the day after its own.
        closes = (of.day + timedelta(days=1) for of in books.holdings.prices if of.symbol == symbol)
        changed |= {of for of in closes if first < of <= day}
    return sorted({*changed, min(changed) - timedelta(days=1), day}) if changed else []


def _point(books: Books, day: date, item: dict) -> dict:
    """What a thing is worth at the end of a day in its own currency, and how many units of a security are held."""
    if item["symbol"]:
        of = [
            one
            for one in portfolio.positions(books.holdings, day)
            if _symbol(one) == item["symbol"].upper() and one.currency == item["source_currency"]
        ]
        return {
            "day": day,
            "units": sum((one.units or ZERO for one in of), ZERO),
            "price": max(of, key=lambda one: one.price_day).price if of else None,
            "native_amount": sum((one.value or ZERO for one in of), ZERO),
        }
    sheet = balance_sheet(books, day)
    value = ZERO
    for line in [*sheet["assets"], *sheet["liabilities"]]:
        typed = line.get("typed")
        if item["account_id"]:
            of_it = line["account_id"] == item["account_id"] and "holdings" not in line
        else:
            of_it = typed is not None and typed.name == item["name"]
        if of_it:
            value += line["native_amount" if item["native_amount"] is not None else "amount"]
    units = None
    if item["account_id"] and item["units"] is not None:
        units = _units(books, day, item["account_id"]) or ZERO
    return {"day": day, "units": units, "price": None, "native_amount": value}


def _is(item: dict, kind: str, name: str) -> bool:
    """A typed value names its thing by its name, whatever its account is called in capitals."""
    of_kind = item["kind"] == kind or (_home_kind(kind) and item["let"] is not None)
    of_kind = of_kind or (kind == pricing.Kind.OTHER_ASSET and item["account_id"] is not None and item["let"] is None)
    return not item["symbol"] and of_kind and item["name"].casefold() == name.casefold()


def _sold_out(books: Books, day: date, symbol: str) -> dict | None:
    """A security of which nothing is left, as the trades of it say."""
    typed = [of for of in books.holdings.trades if of.symbol.upper() == symbol]
    if not typed:
        return None
    return _row(
        books,
        day,
        kind="fund" if any(of.kind == "fund" for of in typed) else "stock",
        symbol=symbol,
        name=symbol,
        source_currency=max(typed, key=lambda of: of.day).currency,
        native_amount=ZERO,
        amount=ZERO,
        units=ZERO,
    )


def one_asset(
    books: Books,
    day: date,
    said: Mapping[UUID, str],
    own: Mapping[str, portfolio.AssetKind],
    known: Records,
    symbol: str | None = None,
    kind: str | None = None,
    name: str | None = None,
) -> dict | None:
    """One thing of a day, what it was worth on each day that it changed, its prices and its records. Before it was had
    it is worth nothing; between two points it stays as at the first. None: there is no such thing."""
    items = assets(books, day, said, own)
    if symbol:
        wanted = symbol.upper()
        item = next((of for of in items if (of["symbol"] or "").upper() == wanted), None)
        item = item or _sold_out(books, day, wanted)
    else:
        item = next((of for of in items if _is(of, kind, name)), None)
    if item is None:
        return None
    wanted = item["symbol"].upper() if item["symbol"] else None
    records = _security_records(books, day, wanted, known) if wanted else _records(books, day, item, known)
    lines = holdings(books, day)["holdings"] if wanted else []
    held = [of for of in lines if (of["symbol"] or of["name"]).upper() == wanted]
    return item | {
        "series": [_point(books, of, item) for of in _days(books, day, wanted, records)],
        "records": records,
        "prices": _prices(books, day, wanted) if wanted else [],
        "accounts": [{"account_id": of["account_id"], "name": of["account"], "units": of["units"]} for of in held],
    }
