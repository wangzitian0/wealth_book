"""A person types what was bought, uploads what is held and the bank's dividend, and reads how the investment did.
Every name, symbol and number is invented. The expected figures are the arithmetic of what follows:

- 10 units bought for 1000 on 2025-01-01 and 10 more for 1100 on 2025-10-01; a dividend of 30 on 2025-09-01.
- 10 units worth 1050 on 2025-04-01, and 20 worth 2400 on 2026-01-01.
- XIRR: -1000 +30 -1100 +2400 are worth nothing together at 26.53% a year.
- From 2025-04-01, cut at the purchase: 10 units are worth 1100 there, at its price, so 20 are worth 2200 after it.
  (2200 + 30 - 1100 - 1050) / 1050, then (2400 - 2200) / 2200: together 17.40%.
- Dividend yield: 30 / 2400 = 1.25%.
"""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_holdings import EXPORT as HOLDINGS
from test_reports import LAYOUT
from test_trades import meadow, trade

BANK = (
    b"Everyday account of,555-000-111\n"
    b"From,2025-09-01,To,2025-09-30,Opening,5000.00,Closing,5030.00\n"
    b"Date,Details,Amount\n"
    b"2025-09-01,DIVIDEND QZK,30.00\n"
)


# Income that no security of the lists or the trades paid: a coupon of a note, and a dividend of what was never bought.
OTHER_INCOME = (
    b"Everyday account of,555-000-111\n"
    b"From,2025-10-01,To,2025-10-31,Opening,5030.00,Closing,5100.00\n"
    b"Date,Details,Amount\n"
    b"2025-10-02,COUPON HARBOUR NOTE,60.00\n"
    b"2025-10-03,DIVIDEND QZQ,10.00\n"
)


def held(day: str, units: int, price: str, value: str) -> bytes:
    return (
        f"Holdings of,555-000-4444,As of,{day}\n"
        "Symbol,Name,Units,Price,Market Value,Currency\n"
        f"QZK,Quartz Kite Fund,{units},{price},{value},SGD\n"
    ).encode()


def performance(app, start: str = "2025-04-01", end: str = "2026-01-01") -> tuple[list, list[str]]:
    found = report(app, "performance", start_date=start, end_date=end)
    names = ("xirr", "time_weighted_return", "dividend_yield")
    return [None if found[name] is None else Decimal(found[name]) for name in names], found["notes"]


@pytest.mark.uc("UC-39")
def test_the_trades_the_dividends_and_the_holdings_say_how_an_investment_did(start, sign_in, work, model, read_files):
    model.judges = lambda payers: [{"index": of["index"], "category": "INVESTMENT_INCOME", "why": "x"} for of in payers]
    model.says("Holdings of", HOLDINGS)
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    for name, content in (
        ("april.csv", held("2025-04-01", 10, "105.00", "1050.00")),
        ("january.csv", held("2026-01-01", 20, "120.00", "2400.00")),
        ("bank.csv", BANK),
    ):
        upload(app, name, content)
        read_files(app)
    booked(app)

    figures, notes = performance(app)
    assert figures == [None, None, Decimal("1.25")]
    assert notes[-1] == "A return needs the trades that bought what is held."

    # One of the two purchases: the lists hold more than was bought, and no return is made up of that.
    trade(app, "QZK", "BUY", "2025-01-01", "10", "100")
    figures, notes = performance(app)
    assert figures == [None, None, Decimal("1.25")]
    assert notes == ["On Jan 1, 2026 the holdings lists and the typed trades do not have the same units of QZK."]

    second = trade(app, "QZK", "BUY", "2025-10-01", "10", "110")
    figures, notes = performance(app)
    assert (figures, notes) == ([Decimal("26.53"), Decimal("17.40"), Decimal("1.25")], [])
    found = report(app, "performance", start_date="2025-04-01", end_date="2026-01-01")
    assert [Decimal(found[name]) for name in ("value_at_start", "value", "bought", "sold", "dividends")] == [
        1050,
        2400,
        1100,
        0,
        30,
    ]

    # A period that begins before anything is listed has no return of its own; the yearly rate of all still holds.
    figures, notes = performance(app, start="2024-12-31")
    assert figures == [Decimal("26.53"), None, Decimal("1.25")]
    assert notes == ["The return of the period needs holdings on Dec 31, 2024."]

    upload(app, "other.csv", OTHER_INCOME)
    read_files(app)
    booked(app)
    figures, notes = performance(app)
    assert figures == [Decimal("26.53"), Decimal("17.40"), Decimal("1.25")]
    assert notes == [
        "2 dividends name no security that was bought or is held: they are in no figure of the investments."
    ]
    found = report(app, "performance", start_date="2025-04-01", end_date="2026-01-01")
    assert Decimal(found["dividends"]) == 30

    # What the bank does not name, a person does, with no tax to say: it counts. 30 and 60 on 2400.
    said = {"day": "2025-10-02", "currency": "SGD", "net": "60"}
    assert app.put("/dividends", json=said).status_code == 422  # nothing is said of it
    assert app.put("/dividends", json={**said, "security": "QZK"}).status_code == 204
    figures, notes = performance(app)
    assert figures[2] == Decimal("3.75")
    assert notes == ["1 dividend names no security that was bought or is held: it is in no figure of the investments."]
    # The tax that is typed afterwards, with no name again, is of the same payment: 30 and 72.
    assert app.put("/dividends", json={**said, "tax": "12"}).status_code == 204
    named = [of for of in app.get("/dividends").json()["items"] if of["security"]]
    assert [(of["security"], Decimal(of["gross"])) for of in named] == [("QZK", 72)]
    assert performance(app)[0][2] == Decimal("4.25")
    assert app.delete(f"/dividends/{named[0]['id']}").status_code == 204

    assert app.delete(f"/trades/{second}").status_code == 204
    assert performance(app)[0] == [None, None, Decimal("1.25")]


@pytest.mark.uc("UC-39")
def test_the_return_of_a_period_is_that_of_the_money_that_was_in_at_each_time(start, sign_in, work, model, read_files):
    model.says("Holdings of", HOLDINGS)
    app = sign_in(start())
    work(**model.settings)
    for name, content in (
        ("start.csv", held("2025-04-01", 10, "10.00", "100.00")),
        ("end.csv", held("2026-01-01", 1010, "11.00", "11110.00")),
    ):
        upload(app, name, content)
        read_files(app)
    booked(app)
    trade(app, "QZK", "BUY", "2025-01-01", "10", "10")
    # A hundred times as much is put in, at the same price, and then the price rises by a tenth: that is the return.
    trade(app, "QZK", "BUY", "2025-10-01", "1000", "10")
    figures, notes = performance(app)
    assert (figures[1], notes) == (Decimal("10.00"), [])

    # Of a second security nothing says what it was worth on the day of that purchase: no figure is made up for it.
    trade(app, "QZL", "BUY", "2025-02-01", "1", "50")
    second = (
        b"Holdings of,555-000-5555,As of,2026-01-01\n"
        b"Symbol,Name,Units,Price,Market Value,Currency\n"
        b"QZL,Quartz Lantern Fund,1,60.00,60.00,SGD\n"
    )
    first = (
        b"Holdings of,555-000-5555,As of,2025-04-01\n"
        b"Symbol,Name,Units,Price,Market Value,Currency\n"
        b"QZL,Quartz Lantern Fund,1,50.00,50.00,SGD\n"
    )
    for name, content in (("second.csv", second), ("first.csv", first)):
        upload(app, name, content)
        read_files(app)
    booked(app)
    figures, notes = performance(app)
    assert figures[1] is None
    assert notes == ["The return of the period needs the price of QZL on Oct 1, 2025, when money went in or out."]

    # A person states it, and the figure is there again.
    state = {"symbol": "QZL", "day": "2025-10-01", "currency": "SGD", "price": "55"}
    assert app.put("/prices", json=state).status_code == 204
    figures, notes = performance(app)
    assert figures[1] is not None and notes == []


@pytest.mark.uc("UC-39")
def test_the_year_has_its_realized_gain_and_dividends_and_each_figure_its_source(
    start, sign_in, work, model, read_files
):
    model.says("Holdings of", HOLDINGS)
    app = sign_in(start())
    work(**model.settings)
    upload(app, "meadow.csv", meadow("2026-01-31", "QZM,Quartz Meadow Fund,10,150.00,1500.00,SGD"))
    read_files(app)
    booked(app)
    trade(app, "QZM", "BUY", "2025-01-05", "20", "100")
    trade(app, "QZM", "SELL", "2025-12-10", "5", "120")
    trade(app, "QZM", "SELL", "2026-01-10", "5", "150")
    for day, gross, tax in (("2025-12-20", "40", None), ("2026-02-10", "100", "30")):
        said = {"day": day, "currency": "SGD", "gross": gross, "tax": tax, "security": "QZM"}
        assert app.post("/dividends", json=said).status_code == 204

    found = report(app, "performance", end_date="2026-03-31")
    assert (Decimal(found["realized_gain"]), Decimal(found["dividend_income"])) == (250, 100), found
    sources = {(of["figure"], of["label"], of["file_name"]) for of in found["sources"]}
    assert sources >= {
        ("value", "Harbour Brokers 6666: holdings listed on 2026-01-31", "meadow.csv"),
        ("realized_gain", "Sale of 5 QZM on 2026-01-10, typed by you", None),
        ("dividend_income", "Dividend QZM of 2026-02-10, recorded by you", None),
        ("bought_and_sold", "3 trades that you typed", None),
    }, sources

    def price(day: str) -> tuple:
        (of,) = report(app, "holdings", as_of_date=day)["holdings"]
        return of["price_date"], of["price_source"], of["stale"]

    assert price("2026-01-31") == ("2026-01-31", "list", False)
    assert price("2026-03-31") == ("2026-01-31", "list", True)
    said = {"symbol": "QZM", "day": "2026-03-31", "currency": "SGD", "price": "160"}
    assert app.put("/prices", json=said).status_code == 204
    # A day is priced with the close before it: what is typed for 31 March prices 1 April, and not its own day.
    assert price("2026-03-31") == ("2026-01-31", "list", True)
    assert price("2026-04-01") == ("2026-03-31", "typed", False)
    sources = report(app, "performance", end_date="2026-04-01")["sources"]
    assert ("value", "Price of QZM on 2026-03-31, typed by you") in {(of["figure"], of["label"]) for of in sources}

    # A sale that no movement of the books is and that no list covers is to reconcile: it moved no money, and the
    # figures have what it gained.
    def figures() -> dict:
        found = report(app, "performance", end_date="2026-03-31")
        return {name: of for name, of in found.items() if name != "sources"} | {"sources": len(found["sources"])}

    before = figures()
    of_nothing = trade(app, "QZM", "SELL", "2026-03-20", "2", "200")
    (listed,) = [of for of in app.get("/trades").json()["items"] if of["id"] == of_nothing]
    assert listed["to_reconcile"] is True
    assert Decimal(figures()["realized_gain"]) == Decimal(before["realized_gain"]) + 200  # 2 units of 100 sold at 200
