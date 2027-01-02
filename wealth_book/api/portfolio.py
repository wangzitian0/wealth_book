"""`/dividends`: the dividends of the books, and what a person says was withheld from them. `/trades`: what a person
types of a purchase or a sale, with the lots that are open and what each sale gained. `/prices/fetch`: the price of
what is held, asked of the market. `/assets`:
anything that a person adds, with the account that paid for it, what is bought, sold, taken out or paid back of it
afterwards, and the kinds of things of one's own."""

from dataclasses import asdict
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from wealth_book import book, ledger, portfolio, pricing, reporting
from wealth_book.api.deps import CurrentUser, Name, Text, enqueue_matching
from wealth_book.money import Currency, to_money
from wealth_book.platform.errors import Conflict, Invalid, NotFound

router = APIRouter(tags=["portfolio"])

# An amount that is stored, above zero.
AMOUNT = Field(gt=0, max_digits=19, decimal_places=4)


class Withheld(BaseModel):
    day: date  # of the payment, as a statement lists it
    currency: str
    net: Decimal = AMOUNT  # what arrived
    tax: Decimal | None = Field(default=None, gt=0, max_digits=19, decimal_places=4)  # None: not said here
    security: Text = Field(default="", max_length=200)  # that paid it; one of the two is said


class RecordedDividend(BaseModel):
    day: date  # that it was paid
    currency: str
    gross: Decimal = AMOUNT
    tax: Decimal | None = Field(default=None, gt=0, max_digits=19, decimal_places=4)  # that was withheld
    security: Name  # that paid it
    account_id: UUID | None = None  # that received it; none: `Brokerage Cash` of the currency


class DividendOut(BaseModel):
    id: UUID | None  # of what was said of it; None: nothing was
    day: date
    currency: str
    net: Decimal
    tax: Decimal
    gross: Decimal
    security: str
    memo: str | None  # of the movement in the books; None: the books have no such payment
    recorded: bool  # True: the person recorded it, and deleting it takes its money out of the books


class DividendList(BaseModel):
    items: list[DividendOut]  # the newest day first


@router.get("/dividends", response_model=DividendList)
async def dividends(user_id: CurrentUser):
    found = await portfolio.dividends(user_id, *await ledger.journal(user_id, until=date.max))
    return {
        "items": [
            DividendOut(
                id=of.record_id,
                day=of.day,
                currency=of.currency,
                net=of.net,
                tax=of.tax,
                gross=of.gross,
                security=of.security,
                memo=None if of.entry is None else of.entry.memo,
                recorded=of.recorded,
            )
            for of in sorted(found, key=lambda of: of.day, reverse=True)
        ]
    }


@router.put("/dividends", status_code=204)
async def put_withheld(body: Withheld, user_id: CurrentUser) -> None:
    await portfolio.put_withheld(user_id, body.day, body.currency, body.net, body.tax, body.security.strip())


@router.post("/dividends", status_code=204)
async def record_dividend(body: RecordedDividend, user_id: CurrentUser) -> None:
    await portfolio.record_dividend(
        user_id, body.day, body.currency, body.gross, body.tax, body.security, body.account_id
    )


@router.delete("/dividends/{record_id}", status_code=204)
async def delete_withheld(record_id: UUID, user_id: CurrentUser) -> None:
    await portfolio.delete_withheld(user_id, record_id)


class TradeIn(BaseModel):
    day: date
    side: portfolio.Side
    symbol: Name  # or the name of a security that has no symbol
    units: Decimal = Field(gt=0, max_digits=23, decimal_places=6)
    # Of one unit. None: its worth is that of the day before, as far as a price is known.
    price: Decimal | None = Field(default=None, gt=0, max_digits=23, decimal_places=8)
    currency: str
    fees: Decimal = Field(default=Decimal(0), ge=0, max_digits=19, decimal_places=4)
    method: portfolio.Method = portfolio.Method.FIFO  # which units a sale takes
    account_id: UUID | None = None  # the account that bought or sold, where the person says
    cash_account_id: UUID | None = None  # that paid it or received its money, where no statement is to say it


class AssetKind(StrEnum):
    STOCK = "stock"
    FUND = "fund"
    PROPERTY = "property"
    CAR = "car"
    GOLD = "gold"
    WEALTH_PRODUCT = "wealth_product"
    MONEY_LENT = "money_lent"
    OTHER = "other"


# Of these, a unit has a price of the market, and what is had is a trade. Each other one is an account of its own.
_SECURITIES = (AssetKind.STOCK, AssetKind.FUND)
_NATURES = {AssetKind.PROPERTY: ledger.Nature.PROPERTY, AssetKind.MONEY_LENT: ledger.Nature.RECEIVABLE}
# Of these the amount is all there is: no units and no price.
_MONEY = (AssetKind.WEALTH_PRODUCT, AssetKind.MONEY_LENT)
# What the memo of a payment says was done with the money, and of what came back.
_PAID = {AssetKind.MONEY_LENT: "Lent", AssetKind.WEALTH_PRODUCT: "Deposited"}
_BACK = {AssetKind.MONEY_LENT: "Paid back", AssetKind.WEALTH_PRODUCT: "Withdrew"}


class Payer(BaseModel):
    """Which line of a statement is the money of what is typed, where the person says."""

    link_transaction_id: UUID | None = None  # that line is it: `line.transaction_id` of `POST /assets/preview`
    separate_payment: bool | None = None  # true: it is another payment, and no line that is there now is it


class NewAsset(Payer):
    """Anything that a person has: what it is, how much of it, and which money paid for it."""

    kind: AssetKind
    name: Name  # of a stock or a fund, its symbol where it has one
    currency: str
    quantity: Decimal = Field(gt=0, max_digits=23, decimal_places=6)
    # Of one unit. None, of a stock or a fund: its worth is that of the day before, as far as a price is known. None, of
    # money lent or deposited: `quantity` is the amount.
    price: Decimal | None = Field(default=None, gt=0, max_digits=23, decimal_places=8)
    day: date
    paid_from: UUID | None = None  # the account that paid it; None: it was had already, and no money moves
    let: bool = False  # of a property: it is let, so what its value changes by is profit
    custom_kind_id: UUID | None = None  # a kind of one's own (`GET /asset-kinds`), with `kind` "other"


class AddedAsset(BaseModel):
    trade_id: UUID | None = None  # of a stock or a fund
    account_id: UUID | None = None  # of any other thing
    # True: the statement of that day does not list the payment. It is in `/to-confirm` and in no report until answered.
    waits: bool = False


class TradeId(BaseModel):
    id: UUID


class TradePayment(BaseModel):
    """A movement of the books beside a trade: its payment, or one that may be."""

    entry_id: UUID
    day: date
    memo: str
    amount: Decimal  # what it moves into or out of the investments, in the currency of the trade


class TradeOut(TradeIn):
    id: UUID
    symbol: str
    price: Decimal
    price_stated: bool  # False: the person said none, and it is the price of the day
    amount: Decimal  # what a purchase cost with its fees, or what a sale brought less them
    cost: Decimal | None  # of the units that a sale took; None for a purchase, and where too few are recorded
    gain: Decimal | None
    in_reports: bool  # a sale that the reports have the gain of
    to_reconcile: bool  # no movement of the books is it yet, and no list covers its day: it moves no money
    had: bool  # it was had already: its money is against the opening balances, so none moved
    payment: TradePayment | None  # its payment; of one to reconcile, a movement that may be it
    judged: str  # why the model attached the payment; "": it did not


class SaidPayment(BaseModel):
    entry_id: UUID
    same: bool  # True: that movement is the payment of the trade; False: it is not


class OpenLots(BaseModel):
    symbol: str
    currency: str
    units: Decimal
    cost: Decimal
    since: date  # of the oldest lot


class OpenLot(BaseModel):
    symbol: str
    currency: str
    day: date  # of its purchase
    units: Decimal  # that are not sold
    cost: Decimal  # of those, with their share of the fees


class SoldLot(BaseModel):
    """What one sale took."""

    symbol: str
    currency: str
    acquired: date | None  # the oldest purchase that it took from; None: more were sold than are recorded as bought
    sold: date
    units: Decimal
    cost: Decimal | None
    proceeds: Decimal  # less the fees
    gain: Decimal | None
    days: int | None  # from `acquired` to `sold`


class ListingAccount(BaseModel):
    id: UUID  # what a trade names as its account_id
    name: str
    symbols: list[str]  # of every security that a list of it showed


class TradeList(BaseModel):
    items: list[TradeOut]  # the newest day first
    open: list[OpenLots]  # what the purchases leave after the sales, up to `as_of_date`
    lots: list[OpenLot]  # the same, purchase by purchase
    sold: list[SoldLot]  # the sales up to `as_of_date`, the oldest first
    accounts: list[ListingAccount]  # that lists of holdings are of: a trade can say that it is of one


def _sold(sale: portfolio.Sale) -> dict:
    of = sale.trade
    acquired = None if sale.taken is None else min(lot.day for lot in sale.taken)
    return {
        "symbol": of.symbol,
        "currency": of.currency,
        "acquired": acquired,
        "sold": of.day,
        "units": of.units,
        "cost": sale.cost,
        "proceeds": of.amount,
        "gain": sale.gain,
        "days": None if acquired is None else (of.day - acquired).days,
    }


@router.get("/trades", response_model=TradeList)
async def trades(user_id: CurrentUser, as_of_date: date | None = None):
    found = await portfolio.reconciliation(user_id)
    typed = found.trades
    lots = portfolio.lots_of(typed)
    sales = {sale.trade.id: sale for sale in lots.sales}
    opening = {of.id for of in await ledger.accounts(user_id) if of.nature is ledger.Nature.OPENING}
    on_day = portfolio.lots_of(typed, as_of_date or date.max)
    items = []
    for of in sorted(typed, key=lambda of: of.day, reverse=True):
        sale = sales.get(of.id)
        cost, gain = (sale.cost, sale.gain) if sale else (None, None)
        in_reports = sale is not None and (of.id in found.paid or of.id in found.standing)
        payment = found.paid.get(of.id) or found.waiting.get(of.id)
        said = {**asdict(of), "amount": of.amount, "cost": cost, "gain": gain, "in_reports": in_reports}
        said |= {"to_reconcile": of.id in found.open, "judged": found.judged.get(of.id, "")}
        said["payment"] = payment and {
            "entry_id": payment.entry.id,
            "day": payment.entry.day,
            "memo": payment.entry.memo,
            "amount": payment.amount,
        }
        said["had"] = payment is not None and any(line.account_id in opening for line in payment.entry.lines)
        items.append(said)
    lots_open = []
    purchases = []
    for (symbol, currency), of in sorted(on_day.open.items()):
        purchases += [
            {
                "symbol": symbol,
                "currency": currency,
                "day": lot.day,
                "units": lot.units,
                "cost": to_money(lot.units * lot.unit_cost),
            }
            for lot in of
        ]
        if of:
            units = sum((lot.units for lot in of), Decimal(0))
            cost = to_money(sum((lot.units * lot.unit_cost for lot in of), Decimal(0)))
            lots_open.append({"symbol": symbol, "currency": currency, "units": units, "cost": cost, "since": of[0].day})
    holders = portfolio.listing_accounts(await portfolio.load(user_id))
    named = [{"id": key, "name": name, "symbols": symbols} for key, name, symbols in holders]
    sold = [_sold(sale) for sale in on_day.sales]
    return {"items": items, "open": lots_open, "lots": purchases, "sold": sold, "accounts": named}


@router.post("/trades", response_model=TradeId, status_code=201)
async def add_trade(body: TradeIn, user_id: CurrentUser):
    return {"id": await _add_trade(user_id, body)}


async def _add_trade(
    user_id: UUID, body: TradeIn, *, owned: bool = False, kind: str | None = None, replaces: UUID | None = None
) -> UUID:
    into = None
    if body.cash_account_id:
        into = await portfolio.broker_account(
            user_id, body.symbol, body.currency, body.account_id, body.cash_account_id
        )
    said = body.model_dump()
    if body.price is None:
        said["price"] = await portfolio.price_of_day(user_id, body.symbol.upper(), body.currency.upper(), body.day)
        if said["price"] is None:
            raise Invalid(f"No price of {body.symbol.upper()} before {body.day} is known: type the price")
    said |= {"into_id": into, "price_stated": body.price is not None, "owned": owned}
    trade_id = await portfolio.add_trade(user_id, **said, kind=kind, replaces=replaces)
    await enqueue_matching(user_id)
    return trade_id


class AssetRow(BaseModel):
    """One thing that a person has beside their money, or owes beside it."""

    kind: str  # of `POST /assets`; of a thing that only values were typed of, the kind of those
    symbol: str | None
    name: str
    group: Literal["property", "funds", "stocks", "other"]
    units: Decimal | None
    price: Decimal | None
    price_day: date | None  # of the price, or of the typed value
    price_source: Literal["statement", "typed", "fetched", "added"] | None  # what says its worth
    source_currency: str
    native_amount: Decimal | None  # None: it has money in more than one currency, or no price
    rate: Decimal | None  # of `source_currency` on the day
    rate_day: date | None
    amount: Decimal | None  # None: no price or no rate is known
    account_id: UUID | None  # of a thing that was added as an account
    owed: bool  # True: it is owed, not had
    custom_kind_id: UUID | None = None  # of a thing of a kind of one's own, whose `kind` is "other"
    kind_name: str | None = None
    unit: str | None = None  # what one of it is called, of a kind of one's own
    let: bool | None  # of a property: whether it is let; None: it is none


class AssetList(BaseModel):
    currency: str
    total: Decimal  # of what is had; what is owed is not in it
    items: list[AssetRow]


class AssetPoint(BaseModel):
    day: date  # the figures stay so up to the day of the next point
    units: Decimal | None
    price: Decimal | None
    native_amount: Decimal


class AssetRecord(BaseModel):
    day: date
    origin: Literal["statement", "derived", "matched", "opening", "before_books", "to_match", "typed"]
    side: Literal["BUY", "SELL"] | None  # None: it says what the thing is worth
    units: Decimal | None
    price: Decimal | None
    native_amount: Decimal | None
    source_currency: str | None
    trade_id: UUID | None  # a typed trade: `PUT` and `DELETE /trades/{trade_id}`
    transaction_id: UUID | None
    file_id: UUID | None
    valuation_id: UUID | None  # a typed value: `DELETE /valuations/{id}`


class AssetPrice(BaseModel):
    day: date
    price: Decimal
    currency: str
    source: Literal["statement", "typed", "fetched", "trade"]


class AssetAccount(BaseModel):
    account_id: UUID
    name: str
    units: Decimal | None


class Asset(AssetRow):
    currency: str  # of the books, which `amount` is in
    series: list[AssetPoint]  # the oldest first
    records: list[AssetRecord]  # the newest first
    prices: list[AssetPrice]  # of a security, the newest first
    accounts: list[AssetAccount]  # that hold a security


class AssetUse(BaseModel):
    name: Name
    let: bool


class PaymentLine(BaseModel):
    transaction_id: UUID
    day: date
    memo: str
    amount: Decimal
    currency: str


class AssetPreview(BaseModel):
    # "match": a line of a statement paid it; "taken": that line pays something else already; "settled": it is already
    # filed as something else; "not_listed": the statements list all the money of that day and no such payment;
    # "waits": no statement of that day is in yet; "no_payment": none was asked for.
    outcome: Literal["match", "taken", "settled", "not_listed", "waits", "no_payment"]
    line: PaymentLine | None


class NewAssetKind(BaseModel):
    name: Name
    unit: Name  # what one of them is called
    price_source: Literal["typed", "statement", "market"]


class AssetKindOut(NewAssetKind):
    id: UUID


class AssetKindList(BaseModel):
    items: list[AssetKindOut]  # of one's own; the built-in kinds are the values of `kind` of `POST /assets`


@router.get("/asset-kinds", response_model=AssetKindList)
async def asset_kinds(user_id: CurrentUser):
    return {"items": [asdict(of) for of in await portfolio.own_kinds(user_id)]}


@router.post("/asset-kinds", response_model=AssetKindOut, status_code=201)
async def add_asset_kind(body: NewAssetKind, user_id: CurrentUser):
    return asdict(await portfolio.add_kind(user_id, body.name, body.unit, body.price_source))


@router.delete("/asset-kinds/{kind_id}", status_code=204)
async def remove_asset_kind(kind_id: UUID, user_id: CurrentUser) -> None:
    await portfolio.remove_kind(user_id, kind_id)


async def _own_kinds(user_id: UUID) -> dict[str, portfolio.AssetKind]:
    return {str(of.id): of for of in await portfolio.own_kinds(user_id)}


@router.get("/assets", response_model=AssetList)
async def assets(user_id: CurrentUser, as_of_date: date | None = None):
    """Each thing that is held, from the statements and from what was typed."""
    day = as_of_date or date.today()
    books = await reporting.books_for(user_id, day)
    items = reporting.assets(books, day, await book.asset_kinds(user_id), await _own_kinds(user_id))
    total = sum((of["amount"] or Decimal(0) for of in items if not of["owed"]), Decimal(0))
    return {"currency": books.base, "total": total, "items": items}


async def _known_of_records(user_id: UUID, books: reporting.Books) -> reporting.Records:
    """What the records of a thing need beside the books: which payments were found, and what waits."""
    found = await portfolio.reconciliation(user_id)
    opening = {of.id for of in await ledger.accounts(user_id) if of.nature is ledger.Nature.OPENING}
    typed = [of.id for of in books.entries if of.typed]
    return reporting.Records(
        matched=(await book.rows_of_transactions(user_id, typed)).keys(),
        paid=found.paid.keys(),
        open=found.open,
        had={key for key, of in found.paid.items() if any(line.account_id in opening for line in of.entry.lines)},
        payments={key: of.entry.id for key, of in found.paid.items()},
        waiting=await book.waiting_lines(user_id),
    )


@router.get("/assets/item", response_model=Asset)
async def asset(
    user_id: CurrentUser,
    symbol: Annotated[str | None, Query(max_length=200)] = None,
    kind: Annotated[str | None, Query(max_length=200)] = None,
    name: Annotated[str | None, Query(max_length=200)] = None,
):
    """One security by `symbol`, or one typed thing by `kind` and `name`."""
    if not symbol and not (kind and name):
        raise Invalid("Say the symbol of a security, or the kind and the name of a thing")
    day = date.today()
    books = await reporting.books_for(user_id, day)
    said = await book.asset_kinds(user_id)
    known = await _known_of_records(user_id, books)
    found = reporting.one_asset(books, day, said, await _own_kinds(user_id), known, symbol, kind, name)
    if found is None:
        raise NotFound("Asset not found")
    return found | {"currency": books.base}


@router.post("/assets/preview", response_model=AssetPreview)
async def preview_asset(body: NewAsset, user_id: CurrentUser):
    """What `POST /assets` would do with the payment. Nothing is written."""
    await _check(user_id, body)
    if body.paid_from is None:
        return {"outcome": "no_payment", "line": None}
    amount = await _cost_of(user_id, body)
    found = await book.foresee_payment(user_id, body.day, amount, body.paid_from, body.currency)
    line = None
    if row := found.row:
        transaction_id, _ = await book.filed_row(user_id, row.id)
        line = {"transaction_id": transaction_id, "day": row.on, "memo": row.text}
        line |= {"amount": row.amount, "currency": row.currency}
    return {"outcome": found.outcome, "line": line}


@router.put("/assets/use", status_code=204)
async def set_use(body: AssetUse, user_id: CurrentUser) -> None:
    """Say whether a property is let or lived in: what its value changes by is profit then, or stands beside it."""
    homes = (ledger.Nature.PROPERTY, ledger.Nature.INVESTMENT_PROPERTY)
    nature = homes[body.let]
    accounts = await ledger.accounts(user_id)
    found = [of for of in accounts if of.nature in homes and of.name.casefold() == body.name.casefold()]
    for account in found:
        await book.change_account(user_id, account.id, {"kind": nature})
    if not await pricing.set_let(user_id, body.name, body.let) and not found:
        raise NotFound("Property not found")


async def _cost_of(user_id: UUID, body: NewAsset) -> Decimal:
    """What the thing cost: its units at their price, and of a security without one, at the price of the day."""
    price = body.price or (Decimal(1) if body.kind in _MONEY else None)
    if price is None and body.kind in _SECURITIES:
        price = await portfolio.price_of_day(user_id, body.name.upper(), body.currency.upper(), body.day)
        if price is None:
            raise Invalid(f"No price of {body.name.upper()} before {body.day} is known: type the price")
    if price is None:
        raise Invalid("Type the price of one: no market says what this is worth")
    amount = to_money(body.quantity * price)
    if amount <= 0:
        raise Invalid("A thing without a price cannot be added")
    return amount


async def _check(user_id: UUID, body: NewAsset) -> None:
    if body.custom_kind_id:
        if body.kind is not AssetKind.OTHER:
            raise Invalid("A kind of your own comes with the kind `other`")
        if str(body.custom_kind_id) not in await _own_kinds(user_id):
            raise NotFound("There is no such kind of yours")
    _check_payer(body, body.paid_from)


def _check_payer(body: Payer, paid_from: UUID | None) -> None:
    if body.link_transaction_id and body.separate_payment:
        raise Invalid("Either that line is the payment or it is another one")
    if (body.link_transaction_id or body.separate_payment) and paid_from is None:
        raise Invalid("Say which account paid")


async def _line_to_link(user_id: UUID, transaction_id: UUID, cash_id: UUID, buys: bool) -> UUID:
    """The row that a person names as the money of what they type: one that paid it, or of a sale received it, on the
    account that they name, and that says nothing else yet."""
    _, entries = await ledger.journal(user_id, until=date.max)
    way = ledger.Direction.CREDIT if buys else ledger.Direction.DEBIT
    found = [of for of in entries if of.id == transaction_id]
    if not any(line.account_id == cash_id and line.direction is way for of in found for line in of.lines):
        raise NotFound("No transaction of yours with this id moved that money on that account")
    rows = (await book.rows_of_transactions(user_id, [transaction_id], on=cash_id)).get(transaction_id)
    if not rows:
        raise Invalid("No statement line of that account is that transaction")
    if any(of.typed for of in found):
        raise Conflict("That line pays something else already")
    return rows[0]


async def _say_payer(user_id: UUID, entry_id: UUID, row_id: UUID | None, separate: bool) -> None:
    """Keep what the person says of the line that the new entry is, or is not."""
    if row_id:
        await book.pair(user_id, entry_id, row_id, True)
    # Each line that the books attach is taken off, until the entry stands by itself.
    for _ in range(50 if separate else 0):  # more than the lines of one amount within reach
        rows = (await book.rows_of_transactions(user_id, [entry_id])).get(entry_id)
        if not rows:
            return
        await book.pair(user_id, entry_id, rows[0], False)


async def _waiting(user_id: UUID) -> set[UUID]:
    return {of.transaction_id for of in await book.waiting(user_id)}


@router.post("/assets", response_model=AddedAsset, status_code=201)
async def add_asset(body: NewAsset, user_id: CurrentUser):
    """Add a thing that a person has, from a day on. Paid from an own account of its currency, that movement is the
    purchase and no spending; without one it was had already, against the opening balances. Neither is income.

    The line of a statement that paid it is found by itself. Where that line is filed as something else already, it is
    not taken unless `link_transaction_id` names it; `separate_payment` says that no line that is there is this one."""
    await _check(user_id, body)
    security = body.kind in _SECURITIES
    amount = await _cost_of(user_id, body)
    row_id, separate = None, bool(body.separate_payment)
    if body.link_transaction_id:
        row_id = await _line_to_link(user_id, body.link_transaction_id, body.paid_from, True)
    elif body.paid_from and not separate:
        found = await book.foresee_payment(user_id, body.day, amount, body.paid_from, body.currency)
        separate = found.outcome == "settled"
    before = await _waiting(user_id)
    added: dict = {}
    if security:
        trade = TradeIn(
            day=body.day,
            side=portfolio.Side.BUY,
            symbol=body.name,
            units=body.quantity,
            price=body.price,
            currency=body.currency,
            cash_account_id=body.paid_from,
        )
        added["trade_id"] = await _add_trade(user_id, trade, owned=body.paid_from is None, kind=body.kind.value)
        entry_id = (await portfolio.said_of_trade(user_id, added["trade_id"])).entry_id
    else:
        verb = "Added" if body.paid_from is None else _PAID.get(body.kind, "Bought")
        units = "" if body.kind in _MONEY else f"{body.quantity.normalize():f} "
        nature = _NATURES.get(body.kind, ledger.Nature.OTHER_ASSET)
        if body.kind is AssetKind.PROPERTY and body.let:
            nature = ledger.Nature.INVESTMENT_PROPERTY
        added["account_id"], entry_id = await book.add_asset(
            user_id,
            nature,
            body.name,
            body.currency,
            body.day,
            amount,
            f"{verb} {units}{body.name}",
            body.paid_from,
            str(body.custom_kind_id or body.kind.value),
        )
        if body.kind not in _MONEY:
            await portfolio.keep_units(user_id, entry_id, body.quantity)
    if entry_id:
        await _say_payer(user_id, entry_id, row_id, separate)
    await enqueue_matching(user_id)
    return added | {"waits": bool(await _waiting(user_id) - before)}


class AssetMove(Payer):
    """More of a thing that is kept on an account of its own, or some of it gone: gold bought, a car sold, a deposit
    taken out, money lent that came back."""

    side: portfolio.Side  # BUY: more of it is had; SELL: less
    day: date
    quantity: Decimal = Field(gt=0, max_digits=23, decimal_places=6)  # of money lent or deposited, the amount
    price: Decimal | None = Field(default=None, gt=0, max_digits=23, decimal_places=8)  # of one unit; money has none
    # That paid it, or that received its money. None: no account is said, and it stands as to be reconciled.
    cash_account_id: UUID | None = None


class MovedAsset(BaseModel):
    transaction_id: UUID  # `POST /journal-entries/{id}/void` takes the record away, as of any typed entry
    waits: bool = False  # as of `AddedAsset`


async def _check_held(user_id: UUID, account_id: UUID, body: AssetMove, amount: Decimal, money: bool) -> None:
    """Nothing is taken out or sold that is not there on the day, or on a later one."""
    _, entries = await ledger.journal(user_id, until=date.max)
    units = await portfolio.thing_units(user_id)
    moved = []
    for entry in entries:
        for line in entry.lines:
            if line.account_id != account_id:
                continue
            count = line.amount if money else units.get(entry.id)
            if count is None:  # what is there cannot be counted by the unit
                return
            moved.append((entry.day, ledger.sign(line, ledger.AccountType.ASSET) * count))
    moved.append((body.day, -(amount if money else body.quantity)))
    held = Decimal(0)
    for day, count in sorted(moved, key=lambda of: (of[0], of[1] < 0)):
        held += count
        if held < 0 and day >= body.day:
            raise Invalid("More than is there cannot be taken out or sold")


@router.post("/assets/{account_id}/records", response_model=MovedAsset, status_code=201)
async def move_asset(account_id: UUID, body: AssetMove, user_id: CurrentUser):
    """Record that more of a thing was bought, lent or deposited, or that some was sold, paid back or taken out. None
    of it is income or spending. A sale of units gains what its money is over what they cost, at the mean cost of all
    that were held. The line of a statement is found, or said, as at `POST /assets`."""
    said = (await book.asset_kinds(user_id)).get(account_id)
    account = next((of for of in await ledger.accounts(user_id) if of.id == account_id), None)
    if said is None or account is None:
        raise NotFound("There is no such thing of yours")
    money = said in reporting.MONEY_KINDS
    if money and body.price is not None:
        raise Invalid("Of money the amount is all there is: it has no price")
    if not money and body.price is None:
        raise Invalid("Type the price of one: no market says what this is worth")
    _check_payer(body, body.cash_account_id)
    amount = to_money(body.quantity * (body.price or 1))
    if amount <= 0:
        raise Invalid("A record that moves no money cannot be kept")
    buys = body.side is portfolio.Side.BUY
    if not buys:
        await _check_held(user_id, account_id, body, amount, money)
    row_id = None
    if body.link_transaction_id:
        row_id = await _line_to_link(user_id, body.link_transaction_id, body.cash_account_id, buys)
    kind = AssetKind(said) if said in AssetKind else None
    verb = _PAID.get(kind, "Bought") if buys else _BACK.get(kind, "Sold")
    units = "" if money else f"{body.quantity.normalize():f} "
    before = await _waiting(user_id)
    against = portfolio.unreconciled_account(user_id, Currency(account.currency).code)
    memo = f"{verb} {units}{account.name}"
    entry_id = await book.type_move(user_id, body.day, memo, account_id, body.cash_account_id, against, amount, buys)
    if not money:
        await portfolio.keep_units(user_id, entry_id, body.quantity)
    await _say_payer(user_id, entry_id, row_id, bool(body.separate_payment))
    await enqueue_matching(user_id)
    return {"transaction_id": entry_id, "waits": bool(await _waiting(user_id) - before)}


@router.post("/trades/{trade_id}/payment", status_code=204)
async def say_payment(trade_id: UUID, body: SaidPayment, user_id: CurrentUser) -> None:
    """Say whether a movement of the books is the payment of a trade."""
    await portfolio.say_payment(user_id, trade_id, body.entry_id, body.same)


class HoldingMethod(BaseModel):
    symbol: Name
    method: portfolio.Method


@router.put("/trades/method", status_code=204)
async def set_method(body: HoldingMethod, user_id: CurrentUser) -> None:
    await portfolio.set_method(user_id, body.symbol, body.method)


@router.put("/trades/{trade_id}", status_code=204)
async def change_trade(trade_id: UUID, body: TradeIn, user_id: CurrentUser) -> None:
    """Change a typed trade. One that was had already stays so, unless an account that paid it is said now."""
    old = await portfolio.said_of_trade(user_id, trade_id)
    had = old.entry_id is not None and old.cash_account_id is None and body.cash_account_id is None
    await _add_trade(user_id, body, owned=had, kind=old.kind, replaces=trade_id)


@router.delete("/trades/{trade_id}", status_code=204)
async def delete_trade(trade_id: UUID, user_id: CurrentUser) -> None:
    await portfolio.delete_trade(user_id, trade_id)


class FetchedPrice(BaseModel):
    symbol: str
    day: date  # of the close
    currency: str
    price: Decimal


class FetchedPrices(BaseModel):
    items: list[FetchedPrice]
    not_found: list[str]  # held, and the market has no price of them: they keep what the list says


@router.post("/prices/fetch", response_model=FetchedPrices)
async def fetch_prices(user_id: CurrentUser):
    pricing.ask_again()  # a person asks: the exchange rates that had no answer too, at the next report
    found, missing = await portfolio.fetch_prices(user_id, date.today())
    return {"items": [asdict(of) for of in found], "not_found": missing}
