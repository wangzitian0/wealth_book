"""`/dividends`: the dividends of the books, and what a person says was withheld from them. `/trades`: what a person
types of a purchase or a sale, with the lots that are open and what each sale gained. `/prices/fetch`: the price of
what is held, asked of the market."""

from dataclasses import asdict
from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from wealth_book import ledger, portfolio
from wealth_book.api.deps import CurrentUser, Name, Text
from wealth_book.money import to_money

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
    price: Decimal = Field(gt=0, max_digits=23, decimal_places=8)  # of one unit
    currency: str
    fees: Decimal = Field(default=Decimal(0), ge=0, max_digits=19, decimal_places=4)
    method: portfolio.Method = portfolio.Method.FIFO  # which units a sale takes
    account_id: UUID | None = None  # the account that bought or sold, where the person says
    cash_account_id: UUID | None = None  # that paid it or received its money, where no statement is to say it


class TradeId(BaseModel):
    id: UUID


class TradeOut(TradeIn):
    id: UUID
    symbol: str
    amount: Decimal  # what a purchase cost with its fees, or what a sale brought less them
    cost: Decimal | None  # of the units that a sale took; None for a purchase, and where too few are recorded
    gain: Decimal | None
    in_reports: bool  # a sale that a movement of the books is: the reports have its gain
    to_confirm: bool  # its money is found nowhere and no list covers its day: it changes no holding and no money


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
    typed = await portfolio.load_trades(user_id)
    lots = portfolio.lots_of(typed)
    sales = {sale.trade.id: sale for sale in lots.sales}
    on_day = portfolio.lots_of(typed, as_of_date or date.max)
    accounts, entries = await ledger.journal(user_id, until=date.max)
    listed = portfolio.listed_sales(accounts, entries, lots.sales)
    nowhere = portfolio.unfound(await portfolio.load(user_id), portfolio.movements(accounts, entries, typed))
    items = []
    for of in sorted(typed, key=lambda of: of.day, reverse=True):
        sale = sales.get(of.id)
        cost, gain = (sale.cost, sale.gain) if sale else (None, None)
        said = {**asdict(of), "amount": of.amount, "cost": cost, "gain": gain, "in_reports": of.id in listed}
        said["to_confirm"] = of.id in nowhere
        items.append(said)
    found = []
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
            found.append({"symbol": symbol, "currency": currency, "units": units, "cost": cost, "since": of[0].day})
    holders = portfolio.listing_accounts(await portfolio.load(user_id))
    named = [{"id": key, "name": name, "symbols": symbols} for key, name, symbols in holders]
    sold = [_sold(sale) for sale in on_day.sales]
    return {"items": items, "open": found, "lots": purchases, "sold": sold, "accounts": named}


@router.post("/trades", response_model=TradeId, status_code=201)
async def add_trade(body: TradeIn, user_id: CurrentUser):
    into = None
    if body.cash_account_id:
        into = await portfolio.broker_account(
            user_id, body.symbol, body.currency, body.account_id, body.cash_account_id
        )
    return {"id": await portfolio.add_trade(user_id, **body.model_dump(), into_id=into)}


class HoldingMethod(BaseModel):
    symbol: Name
    method: portfolio.Method


@router.put("/trades/method", status_code=204)
async def set_method(body: HoldingMethod, user_id: CurrentUser) -> None:
    await portfolio.set_method(user_id, body.symbol, body.method)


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
    found, missing = await portfolio.fetch_prices(user_id, date.today())
    return {"items": [asdict(of) for of in found], "not_found": missing}
