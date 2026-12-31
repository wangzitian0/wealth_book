"""The price of what is held is asked of the market, and the reports have it. The market is a stand-in, and every name,
symbol and number is invented."""

import time
from datetime import date, timedelta
from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_holdings import EXPORT

# 10 units of a fund, 5 of a security of Hong Kong, and a fund that the list names in words only.
BROKER = (
    b"Holdings of,555-000-9999,As of,2026-01-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency\n"
    b"QZM,Quartz Meadow Fund,10,100.00,1000.00,SGD\n"
    b"987,Quartz Peak Holdings,5,20.00,100.00,SGD\n"
    b",Quartz Money Market Fund,100,1.00,100.00,SGD\n"
)


# Gold, named in words only, in a second account.
VAULT = (
    b"Holdings of,555-000-8888,As of,2026-01-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency\n"
    b",Gold,2,50.00,100.00,SGD\n"
)


BURR = (
    b"Holdings of,555-000-7777,As of,2026-01-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency\n"
    b"QZB,Quartz Burr Fund,1,10.00,10.00,SGD\n"
)


def held(app) -> dict[str, tuple]:
    found = report(app, "holdings", as_of_date=time.strftime("%Y-%m-%d"))["holdings"]
    return {of["symbol"] or of["name"]: (Decimal(of["price"]), Decimal(of["amount"])) for of in found}


def net_worth(app) -> Decimal:
    sheet = report(app, "balance-sheet", as_of_date=time.strftime("%Y-%m-%d"))
    assert sheet["is_balanced"]
    return Decimal(sheet["net_assets"])


def fetched(app) -> tuple[list[tuple], list[str]]:
    found = app.post("/prices/fetch")
    assert found.status_code == 200, found.text
    items = [(of["symbol"], of["currency"], Decimal(of["price"])) for of in found.json()["items"]]
    return items, found.json()["not_found"]


@pytest.mark.uc("UC-35")
def test_a_price_that_the_market_has_moves_what_is_held_and_the_net_worth(
    start, sign_in, work, model, read_files, rates
):
    model.says("Holdings of", EXPORT)
    app = sign_in(start(**rates.settings))
    work(**model.settings)
    upload(app, "broker.csv", BROKER)
    read_files(app)
    booked(app)
    assert held(app) == {"QZM": (100, 1000), "987": (20, 100), "Quartz Money Market Fund": (1, 100)}
    assert net_worth(app) == 1200

    rates.closes |= {"QZM": "120", "0987.HK": "25"}
    rates.currencies |= {"QZM": "SGD", "0987.HK": "SGD"}
    # The number is asked as the Hong Kong security it is, and the fund in words is not asked at all.
    assert fetched(app) == ([("987", "SGD", 25), ("QZM", "SGD", 120)], ["QUARTZ MONEY MARKET FUND"])
    assert sorted(rates.asked) == ["0987.HK", "QZM"]
    assert held(app) == {"QZM": (120, 1200), "987": (25, 125), "Quartz Money Market Fund": (1, 100)}
    assert net_worth(app) == 1425
    # The books of the end of the month of the list are as the list says: the price is of today.
    assert Decimal(report(app, "balance-sheet", as_of_date="2026-01-31")["net_assets"]) == 1200

    # A quote in another currency than the list's is of another company or market: it changes nothing.
    rates.closes["QZM"], rates.currencies["QZM"] = "90", "USD"
    assert "QZM" in fetched(app)[1]
    assert held(app)["QZM"] == (120, 1200) and net_worth(app) == 1425
    rates.closes["QZM"], rates.currencies["QZM"] = "120", "SGD"

    # What a person states as the close of a day is not replaced by what the market says. Today is priced by the close
    # of the day before.
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    stated = {"symbol": "QZM", "day": yesterday, "currency": "SGD", "price": "150"}
    assert app.put("/prices", json=stated).status_code == 204
    fetched(app)
    assert held(app)["QZM"] == (150, 1500)

    # A price in hundredths of a currency is not taken for one of the currency.
    rates.closes["0987.HK"] = "2500"
    rates.currencies["0987.HK"] = "GBp"
    assert "987" in fetched(app)[1]
    assert held(app)["987"] == (25, 125)

    # What a list only names is not asked of the market, also where the name reads like a ticker.
    upload(app, "vault.csv", VAULT)
    read_files(app)
    booked(app)
    rates.closes["GOLD"], rates.currencies["GOLD"] = "9", "SGD"
    rates.asked.clear()
    assert "GOLD" in fetched(app)[1] and "GOLD" not in rates.asked
    assert held(app)["Gold"] == (50, 100)

    # Another user holds nothing, so nothing is asked for them.
    other = sign_in(start(REGISTRATION_OPEN="true", **rates.settings), "other@example.com")
    assert fetched(other) == ([], [])


@pytest.mark.uc("UC-35")
def test_the_worker_asks_the_market_for_what_is_held_without_being_told(start, sign_in, work, model, read_files, rates):
    model.says("Holdings of", EXPORT)
    app = sign_in(start(**rates.settings))
    first = work(**model.settings)
    upload(app, "broker.csv", BROKER)
    read_files(app)
    booked(app)
    assert net_worth(app) == 1200
    work.stop(first)

    rates.closes["QZM"] = "120"
    rates.currencies["QZM"] = "SGD"
    work(**model.settings, **rates.settings)  # it asks when it starts, and then once a day
    deadline = time.monotonic() + 90
    while net_worth(app) != 1400:
        assert time.monotonic() < deadline, f"no price in 90 s; asked: {rates.asked}"
        time.sleep(0.5)
    assert held(app)["QZM"] == (120, 1200)


@pytest.mark.uc("UC-35")
def test_an_answer_that_fails_for_one_user_leaves_the_prices_of_the_next(
    start, sign_in, work, model, read_files, rates
):
    model.says("Holdings of", EXPORT)
    first = sign_in(start(**rates.settings))
    second = sign_in(start(REGISTRATION_OPEN="true", **rates.settings), "other@example.com")
    worker = work(**model.settings)
    upload(first, "burr.csv", BURR)
    upload(second, "broker.csv", BROKER)
    for app in (first, second):
        read_files(app)
        booked(app)
    work.stop(worker)

    # For the first user the provider answers a price that is no number, which nothing expects.
    rates.closes |= {"QZB": "NaN", "QZM": "120"}
    rates.currencies |= {"QZB": "SGD", "QZM": "SGD"}
    work(**model.settings, **rates.settings)
    deadline = time.monotonic() + 90
    while net_worth(second) != 1400:
        assert time.monotonic() < deadline, f"no price in 90 s; asked: {rates.asked}"
        time.sleep(0.5)
    assert rates.asked.index("QZB") < rates.asked.index("QZM")  # the user that failed came first
    assert held(first) == {"QZB": (10, 10)}
