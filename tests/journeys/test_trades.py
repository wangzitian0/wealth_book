"""A person types purchases and sales; the lots that they leave say what a holding cost and what a sale gained, and
the reports have the gain where a statement lists the money. Every name, symbol and number is invented; the figures
are the arithmetic of the trades below."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_holdings import COLUMNS, UNNAMED, cash, holding, picture, statement
from test_holdings import EXPORT as HOLDINGS
from test_journal import account, bank_account, journal, type_entry
from test_reports import LAYOUT, lines_of

BANK = (
    b"Everyday account of,555-000-111\n"
    b"From,2026-01-01,To,2026-03-31,Opening,5000.00,Closing,4484.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-05,BUY QZA,-1010.00\n"
    b"2026-02-05,BUY QZA,-1300.00\n"
    b"2026-03-05,SELL QZA,1794.00\n"
)
# What a broker lists at the end of March. QZA, QZB and QZC have their cost from the trades, QZD from the list.
HELD = (
    b"Holdings of,555-000-3333,As of,2026-03-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency,Cost\n"
    b"QZA,Quartz Index Fund,8,150.00,1200.00,SGD,\n"
    b"QZB,Quartz Bond Fund,4,150.00,600.00,SGD,999.00\n"
    b"QZC,Quartz Harbour Fund,4,150.00,600.00,SGD,\n"
    b"QZD,Quartz Warrant,5,100.00,500.00,SGD,400.00\n"
)


def trade(app, symbol: str, side: str, day: str, units: str, price: str, **more) -> str:
    said = {"symbol": symbol, "side": side, "day": day, "units": units, "price": price, "currency": "SGD", **more}
    sent = app.post("/trades", json=said)
    assert sent.status_code == 201, sent.text
    return sent.json()["id"]


def sales(app) -> dict[tuple[str, str], tuple]:
    """Each sale: what its units cost, what it gained, and whether the reports have that."""
    return {
        (of["symbol"], of["day"]): (
            None if of["cost"] is None else Decimal(of["cost"]),
            None if of["gain"] is None else Decimal(of["gain"]),
            of["in_reports"],
        )
        for of in app.get("/trades").json()["items"]
        if of["side"] == "SELL"
    }


def open_lots(app) -> dict[str, tuple]:
    found = app.get("/trades").json()["open"]
    return {of["symbol"]: (Decimal(of["units"]), Decimal(of["cost"]), of["since"]) for of in found}


def books(app) -> tuple[dict, list[tuple]]:
    sheet = report(app, "balance-sheet", as_of_date="2026-03-31")
    assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet
    income = report(app, "income-statement", start_date="2026-01-01", end_date="2026-03-31")["income"]
    return {of["name"]: Decimal(of["amount"]) for of in sheet["assets"]}, lines_of(income)


@pytest.mark.uc("UC-33")
def test_typed_trades_say_what_was_sold_cost_by_the_method_named_and_the_books_have_the_gain(
    start, sign_in, work, model, read_files
):
    model.judges = lambda payers: [
        {"index": of["index"], "category": "INVESTMENT_TRADE", "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    model.says("Holdings of", HOLDINGS | {"holdings": COLUMNS | {"date_cell": [0, 3], "cost": 6}})
    app = sign_in(start())
    work(**model.settings)
    upload(app, "bank.csv", BANK)
    read_files(app)
    booked(app)
    # Without the units, the investments are what was paid less what a sale brought.
    assert books(app) == ({"0111": 4484, "Investments": 516}, [])

    # One history for three securities, each sold by its own method: 10 at 100 with a fee of 10, then 10 at 130.
    for symbol, method, sold in (("qza", "FIFO", "05"), ("QZB", "LIFO", "10"), ("QZC", "AvgCost", "11")):
        trade(app, symbol, "BUY", "2026-01-05", "10", "100", fees="10")
        trade(app, symbol, "BUY", "2026-02-05", "10", "130")
        trade(app, symbol, "SELL", f"2026-03-{sold}", "12", "150", fees="6", method=method)
    # A second sale at the mean cost: what is left costs the mean too, not the price of the last purchase.
    trade(app, "QZC", "SELL", "2026-03-12", "4", "150", method="AvgCost")
    trade(app, "QZD", "BUY", "2026-01-05", "3", "10")
    oversold = trade(app, "QZE", "SELL", "2026-03-13", "2", "10")

    # The bank has the money of QZA's trades alone: the others are to reconcile, and the reports have them all the same.
    assert sales(app) == {
        ("QZA", "2026-03-05"): (1270, 524, True),  # 10 of the first lot and 2 of the second
        ("QZB", "2026-03-10"): (1502, 292, True),  # 10 of the second and 2 of the first
        ("QZC", "2026-03-11"): (1386, 408, True),  # 12 at 115.50
        ("QZC", "2026-03-12"): (462, 138, True),  # 4 at 115.50
        ("QZE", "2026-03-13"): (None, None, True),  # more than is recorded as bought: the cost is not known
    }
    assert open_lots(app) == {
        "QZA": (8, 1040, "2026-02-05"),
        "QZB": (8, 808, "2026-01-05"),
        "QZC": (4, 462, "2026-02-05"),
        "QZD": (3, 30, "2026-01-05"),
    }
    # The investments keep the cost of what is left of each, less the units of QZE that nobody bought; the rest of the
    # sales is income. The bank has moved no money but that of QZA.
    gained = 524 + 292 + 408 + 138
    assert books(app) == (
        {"0111": 4484, "Typed trades holdings": 1040 + 808 + 462 + 30, "Investments": -20},
        [("Income - Realized Capital Gains", "SGD", gained, gained)],
    )

    # The method of a holding can be said otherwise afterwards: its lots, the gain of its sale and the books follow.
    # What was frozen keeps what it said.
    kept = app.post("/reports/packages", json={"start_date": "2026-01-01", "end_date": "2026-03-31"}).json()

    def take(symbol: str, method: str) -> None:
        sent = app.put("/trades/method", json={"symbol": symbol, "method": method})
        assert sent.status_code == 204, sent.text

    take("qza", "LIFO")
    assert sales(app)["QZA", "2026-03-05"] == (1502, 292, True)
    assert sales(app)["QZB", "2026-03-10"] == (1502, 292, True)
    assert open_lots(app)["QZA"] == (8, 808, "2026-01-05")
    gained = 292 + 292 + 408 + 138
    assert books(app) == (
        {"0111": 4484, "Typed trades holdings": 808 + 808 + 462 + 30, "Investments": -20},
        [("Income - Realized Capital Gains", "SGD", gained, gained)],
    )
    assert app.get(f"/reports/packages/{kept['id']}").json() == kept
    take("QZA", "FIFO")
    assert app.put("/trades/method", json={"symbol": "QZY", "method": "FIFO"}).status_code == 404
    assert app.put("/trades/method", json={"symbol": "QZA", "method": "HIFO"}).status_code == 422

    # A holding costs what its open lots cost, its share of them where fewer units are held; where the lots do not
    # cover it, what the list says.
    upload(app, "held.csv", HELD)
    read_files(app)
    booked(app)
    held = report(app, "holdings", as_of_date="2026-03-31")["holdings"]
    assert [(of["symbol"], Decimal(of["cost"]), Decimal(of["gain"])) for of in held] == [
        ("QZA", 1040, 160),
        ("QZB", 404, 196),  # 4 of the 8 that are open
        ("QZC", 462, 138),
        ("QZD", 400, 100),
    ]

    # A trade typed wrong is deleted, and the books follow.
    for of in app.get("/trades").json()["items"]:
        if (of["symbol"], of["side"]) == ("QZA", "SELL"):
            assert app.delete(f"/trades/{of['id']}").status_code == 204
    assert app.delete(f"/trades/{oversold}").status_code == 204
    assert books(app)[1] == []

    wrong = {"symbol": "QZA", "side": "BUY", "day": "2026-01-05", "units": "1", "price": "1", "currency": "SGD"}
    for field, value in (("units", "0"), ("currency", "SGX"), ("side", "LEND"), ("symbol", " "), ("method", "HIFO")):
        assert app.post("/trades", json=wrong | {field: value}).status_code == 422, field


# The money of a sale reaches the bank two days after the trade.
LATE = (
    b"Settlement account of,555-000-222\n"
    b"From,2026-01-01,To,2026-03-31,Opening,5000.00,Closing,4600.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-05,BUY QZF,-1000.00\n"
    b"2026-03-07,SELL QZF,600.00\n"
)


@pytest.mark.uc("UC-33")
def test_a_sale_that_is_typed_in_the_journal_and_listed_by_the_bank_counts_once(
    start, sign_in, work, model, read_files
):
    model.judges = lambda payers: [
        {"index": of["index"], "category": "INVESTMENT_TRADE", "why": "as printed"} for of in payers
    ]
    model.says("Settlement account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start())
    work(**model.settings)
    upload(app, "late.csv", LATE)
    read_files(app)
    booked(app)
    trade(app, "QZF", "BUY", "2026-01-05", "10", "100")
    trade(app, "QZF", "SELL", "2026-03-05", "5", "120")

    def once() -> None:
        assert sales(app) == {("QZF", "2026-03-05"): (500, 100, True)}
        assert books(app) == (
            {"0222": 4600, "Typed trades holdings": 500},
            [("Income - Realized Capital Gains", "SGD", 100, 100)],
        )

    once()  # the bank lists the money two days after the trade
    cash = bank_account(app)["id"]
    investments = account(app, "Investments")["id"]
    typed = type_entry(app, "2026-03-05", "Sale of QZF", (cash, "debit", "600"), (investments, "credit", "600"))
    assert typed.status_code == 201, typed.text
    once()  # the typed entry stands for the row: the money and the gain are there once
    assert [of["memo"] for of in journal(app)].count("SELL QZF") == 0


# The bank names the broker, so the money of each trade goes to the account that the broker's list is of.
BROKERED = (
    b"Everyday account of,555-000-333\n"
    b"From,2026-01-01,To,2026-03-31,Opening,5000.00,Closing,5080.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-05,HARBOUR BROKERS BUY QZM,-1000.00\n"
    b"2026-02-10,HARBOUR BROKERS SELL QZM,600.00\n"
    b"2026-03-10,HARBOUR BROKERS SELL QZM,480.00\n"
)


def listed(day: str, units: int, value: str) -> bytes:
    return (
        f"Holdings of,555-000-6666,As of,{day}\n"
        "Symbol,Name,Units,Price,Market Value,Currency\n"
        f"QZM,Quartz Meadow Fund,{units},150.00,{value},SGD\n"
    ).encode()


@pytest.mark.uc("UC-33")
def test_what_is_sold_after_a_list_is_in_the_net_worth_as_money_and_not_as_a_holding_too(
    start, sign_in, work, model, read_files
):
    model.judges = lambda payers: [
        {"index": of["index"], "category": "INVESTMENT_TRADE", "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    model.says("Holdings of", HOLDINGS)
    app = sign_in(start())
    work(**model.settings)
    upload(app, "brokered.csv", BROKERED)
    read_files(app)
    booked(app)
    trade(app, "QZM", "BUY", "2026-01-05", "10", "100")
    trade(app, "QZM", "SELL", "2026-02-10", "4", "150")  # a gain of 200
    trade(app, "QZM", "SELL", "2026-03-10", "6", "80")  # a loss of 120

    def net_worth() -> list[Decimal]:
        """At the end of January, of February and of March."""
        found = []
        for day in ("2026-01-31", "2026-02-28", "2026-03-31"):
            sheet = report(app, "balance-sheet", as_of_date=day)
            assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet
            found.append(Decimal(sheet["net_assets"]))
        return found

    def held(day: str) -> list[tuple]:
        found = report(app, "holdings", as_of_date=day)["holdings"]
        return [(of["symbol"], Decimal(of["units"]), Decimal(of["amount"]), Decimal(of["cost"])) for of in found]

    # No list: the securities are at what was paid for what is left of them.
    assert net_worth() == [5000, 5200, 5080]

    # A list of the end of January, at 150 a unit. Each sale after it takes its units out of it.
    upload(app, "january.csv", listed("2026-01-31", 10, "1500.00"))
    read_files(app)
    booked(app)
    assert net_worth() == [5500, 5500, 5080]
    assert held("2026-02-28") == [("QZM", 6, 900, 600)]
    assert held("2026-03-31") == []
    income = report(app, "income-statement", start_date="2026-01-01", end_date="2026-03-31")["income"]
    assert lines_of(income) == [("Income - Realized Capital Gains", "SGD", 80, 80)]

    # A list that is dated after a sale shows it already.
    upload(app, "february.csv", listed("2026-02-28", 6, "900.00"))
    read_files(app)
    booked(app)
    assert net_worth() == [5500, 5500, 5080]
    assert held("2026-02-28") == [("QZM", 6, 900, 600)]


@pytest.mark.uc("UC-33")
def test_what_was_paid_in_another_currency_is_said_at_the_rate_of_each_day_it_was_paid(
    start, sign_in, work, model, read_files
):
    model.says("Holdings of", HOLDINGS)
    app = sign_in(start())
    work(**model.settings)
    for day, rate in (("2026-01-04", "2"), ("2026-02-04", "3")):
        assert app.put("/exchange-rates", json={"currency": "USD", "day": day, "rate": rate}).status_code == 204
    upload(
        app,
        "dollars.csv",
        b"Holdings of,555-000-8888,As of,2026-03-31\n"
        b"Symbol,Name,Units,Price,Market Value,Currency\n"
        b"QZN,Quartz Ridge Fund,20,30.00,600.00,USD\n",
    )
    read_files(app)
    booked(app)
    trade(app, "QZN", "BUY", "2026-01-05", "10", "10", currency="USD")  # 100 dollars at 2
    trade(app, "QZN", "BUY", "2026-02-05", "10", "20", currency="USD")  # 200 dollars at 3

    [held] = report(app, "holdings", as_of_date="2026-03-31")["holdings"]
    assert [Decimal(held[name]) for name in ("units", "value", "amount", "cost", "cost_amount")] == [
        20,
        600,
        1800,
        300,
        800,
    ]


def of_account(number: str, day: str, *lines: str) -> bytes:
    header = f"Holdings of,555-000-{number},As of,{day}\nSymbol,Name,Units,Price,Market Value,Currency\n"
    return (header + "".join(f"{line}\n" for line in lines)).encode()


def account_of(app, number: str) -> str:
    """The account that lists what is held under a number, as a trade names it."""
    return next(of["id"] for of in app.get("/trades").json()["accounts"] if number in of["name"])


def broker_books(start, sign_in, work, model, rows: bytes):
    model.judges = lambda payers: [
        {"index": of["index"], "category": "INVESTMENT_TRADE", "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    model.says("Holdings of", HOLDINGS)
    app = sign_in(start())
    work(**model.settings)
    upload(app, "bank.csv", b"Everyday account of,555-000-333\n" + rows)
    return app


def units_on(app, day: str) -> dict[str, Decimal]:
    units: dict[str, Decimal] = {}
    for of in report(app, "holdings", as_of_date=day)["holdings"]:
        units[of["symbol"]] = units.get(of["symbol"], 0) + Decimal(of["units"])
    return units


@pytest.mark.uc("UC-33")
def test_a_sale_that_says_its_account_takes_its_units_from_no_other(start, sign_in, work, model, read_files):
    app = broker_books(
        start,
        sign_in,
        work,
        model,
        b"From,2026-01-01,To,2026-03-31,Opening,5000.00,Closing,4500.00\n"
        b"Date,Details,Amount\n"
        b"2026-01-05,HARBOUR BROKERS BUY QZM,-1000.00\n"
        b"2026-01-06,HARBOUR BROKERS BUY QZM SECOND,-1000.00\n"
        b"2026-02-10,HARBOUR BROKERS SELL QZM,1500.00\n",
    )
    # Two accounts of one broker hold ten units each. The first sells all of its, and lists that it has.
    ten = "QZM,Quartz Meadow Fund,10,150.00,1500.00,SGD"
    upload(app, "first.csv", of_account("1111", "2026-01-31", ten))
    upload(app, "second.csv", of_account("2222", "2026-01-31", ten))
    read_files(app)
    booked(app)
    trade(app, "QZM", "BUY", "2026-01-05", "10", "100")
    trade(app, "QZM", "BUY", "2026-01-06", "10", "100")
    trade(app, "QZM", "SELL", "2026-02-10", "10", "150", account_id=account_of(app, "1111"))
    upload(app, "later.csv", of_account("1111", "2026-02-28", "QZQ,Quartz Quay Fund,1,100.00,100.00,SGD"))
    read_files(app)
    booked(app)

    for day in ("2026-02-28", "2026-03-31"):
        sheet = report(app, "balance-sheet", as_of_date=day)
        assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet
        # 4500 of money, the ten units of the second account at 150, and the 100 that the first still lists.
        assert Decimal(sheet["net_assets"]) == 6100
        assert units_on(app, day) == {"QZM": 10, "QZQ": 1}
    nobody = {"symbol": "QZM", "side": "SELL", "day": "2026-02-10", "units": "1", "price": "1", "currency": "SGD"}
    assert app.post("/trades", json=nobody | {"account_id": str(uuid.uuid4())}).status_code == 422


@pytest.mark.uc("UC-33")
def test_units_that_moved_between_accounts_are_not_held_twice_after_a_sale(start, sign_in, work, model, read_files):
    app = broker_books(
        start,
        sign_in,
        work,
        model,
        b"From,2026-01-01,To,2026-03-31,Opening,5000.00,Closing,4500.00\n"
        b"Date,Details,Amount\n"
        b"2026-01-05,HARBOUR BROKERS BUY QZM,-2000.00\n"
        b"2026-02-10,HARBOUR BROKERS SELL QZM,1500.00\n",
    )
    ten = "QZM,Quartz Meadow Fund,10,150.00,1500.00,SGD"
    upload(app, "a.csv", of_account("1111", "2026-01-31", ten))
    upload(app, "b.csv", of_account("2222", "2026-01-31", ten))
    # The second account moves its units to a third. The first sells its own, and has only its old list.
    upload(app, "b-later.csv", of_account("2222", "2026-02-28", "QZQ,Quartz Quay Fund,1,100.00,100.00,SGD"))
    upload(app, "c.csv", of_account("3333", "2026-02-28", ten))
    read_files(app)
    booked(app)
    trade(app, "QZM", "BUY", "2026-01-05", "20", "100")
    trade(app, "QZM", "SELL", "2026-02-10", "10", "150", account_id=account_of(app, "1111"))

    assert units_on(app, "2026-02-28") == {"QZM": 10, "QZQ": 1}
    # 4500 of money, the units of the third account, and the 100 of the second.
    assert Decimal(report(app, "balance-sheet", as_of_date="2026-02-28")["net_assets"]) == 6100


@pytest.mark.uc("UC-33")
def test_units_bought_and_sold_between_two_lists_are_taken_from_no_other_account(
    start, sign_in, work, model, read_files
):
    app = broker_books(
        start,
        sign_in,
        work,
        model,
        # The later purchase does not name the broker: the books have it beside the lists.
        b"From,2026-01-01,To,2026-03-31,Opening,5000.00,Closing,3100.00\n"
        b"Date,Details,Amount\n"
        b"2026-01-05,HARBOUR BROKERS BUY QZM,-2000.00\n"
        b"2026-02-05,BUY UNITS,-500.00\n"
        b"2026-02-20,SALE OF UNITS,600.00\n",
    )
    ten = "QZM,Quartz Meadow Fund,10,100.00,1000.00,SGD"
    upload(app, "a.csv", of_account("1111", "2026-01-31", ten))
    upload(app, "b.csv", of_account("2222", "2026-01-31", ten))
    # The first account's list of the day of the sale still shows the units that the sale takes.
    upload(app, "a-later.csv", of_account("1111", "2026-02-20", ten))
    read_files(app)
    booked(app)
    trade(app, "QZM", "BUY", "2026-01-05", "20", "100")
    trade(app, "QZM", "BUY", "2026-02-05", "5", "100")
    trade(app, "QZM", "SELL", "2026-02-20", "5", "120", account_id=account_of(app, "1111"))

    # The oldest units are sold, which the second account's list knows too: it keeps them all the same.
    for day in ("2026-02-20", "2026-02-28"):
        assert units_on(app, day) == {"QZM": 20}


@pytest.mark.uc("UC-33")
@pytest.mark.parametrize("listed", ["2026-01-31", "2026-02-28"], ids=["before-the-sale", "after-the-sale"])
def test_a_sale_of_an_account_that_never_listed_the_units_takes_them_from_no_other(
    start, sign_in, work, model, read_files, listed
):
    app = broker_books(
        start,
        sign_in,
        work,
        model,
        # Bought and sold by the first account between its lists.
        b"From,2026-01-01,To,2026-03-31,Opening,5000.00,Closing,5500.00\n"
        b"Date,Details,Amount\n"
        b"2026-02-05,HARBOUR BROKERS BUY QZM,-1000.00\n"
        b"2026-02-10,HARBOUR BROKERS SELL QZM,1500.00\n",
    )
    upload(app, "a.csv", of_account("1111", listed, "QZQ,Quartz Quay Fund,1,100.00,100.00,SGD"))
    upload(app, "b.csv", of_account("2222", "2026-02-08", "QZM,Quartz Meadow Fund,10,150.00,1500.00,SGD"))
    read_files(app)
    booked(app)
    trade(app, "QZM", "BUY", "2026-02-05", "10", "100")
    trade(app, "QZM", "SELL", "2026-02-10", "10", "150", account_id=account_of(app, "1111"))

    assert units_on(app, "2026-02-28") == {"QZM": 10, "QZQ": 1}
    # 5500 of money, the ten units of the second account and, from the day of its list, the unit of the first.
    for day, net in (("2026-02-10", 7100 if listed < "2026-02-10" else 7000), ("2026-02-28", 7100)):
        assert Decimal(report(app, "balance-sheet", as_of_date=day)["net_assets"]) == net, day


# A list that prints no number of an account.
UNNUMBERED = (
    b"Positions on,2026-01-31\nSymbol,Name,Units,Price,Market Value\nQZM,Quartz Meadow Fund,10,150.00,1500.00\n"
)


@pytest.mark.uc("UC-33")
def test_a_sale_keeps_its_account_when_a_list_without_a_number_is_read_again(start, sign_in, work, model, read_files):
    model.says("Positions on", UNNAMED)
    app = broker_books(
        start,
        sign_in,
        work,
        model,
        b"From,2026-01-01,To,2026-03-31,Opening,5000.00,Closing,4500.00\n"
        b"Date,Details,Amount\n"
        b"2026-01-05,HARBOUR BROKERS BUY QZM,-2000.00\n"
        b"2026-02-10,HARBOUR BROKERS SELL QZM,1500.00\n",
    )
    file_id = upload(app, "positions.csv", UNNUMBERED)
    upload(app, "b.csv", of_account("2222", "2026-01-31", "QZM,Quartz Meadow Fund,10,150.00,1500.00,SGD"))
    read_files(app)
    booked(app)

    def said() -> str:
        return next(of["id"] for of in app.get("/trades").json()["accounts"] if "2222" not in of["name"])

    def units() -> list[str]:
        found = report(app, "holdings", as_of_date="2026-02-28")["holdings"]
        return ["2222" if "2222" in of["account"] else "positions" for of in found if Decimal(of["units"]) == 10]

    before = said()
    trade(app, "QZM", "BUY", "2026-01-05", "20", "100")
    trade(app, "QZM", "SELL", "2026-02-10", "10", "150", account_id=before)
    assert units() == ["2222"]

    assert app.post(f"/files/{file_id}/reading").status_code == 202
    read_files(app)
    booked(app)
    assert said() != before  # the account of the list has another id now
    assert units() == ["2222"]  # and it is still the one that sold


JANUARY_BANK = (
    b"From,2026-01-01,To,2026-01-31,Opening,5500.00,Closing,5000.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-05,HARBOUR BROKERS BUY QZM,-500.00\n"
)
FEBRUARY_BANK = (
    b"Everyday account of,555-000-333\n"
    b"From,2026-02-01,To,2026-02-28,Opening,5000.00,Closing,3400.00\n"
    b"Date,Details,Amount\n"
    b"2026-02-11,HARBOUR BROKERS BUY QZM,-1600.00\n"
)
TEN = "QZM,Quartz Meadow Fund,10,150.00,1500.00,SGD"


def worth(app, day: str = "2026-02-28") -> Decimal:
    sheet = report(app, "balance-sheet", as_of_date=day)
    assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet
    return Decimal(sheet["net_assets"])


def typed_of(app) -> list[tuple[str, bool]]:
    """Each typed trade, the newest day first: its day, and whether it is to reconcile."""
    return [(of["day"], of["to_reconcile"]) for of in app.get("/trades").json()["items"]]


@pytest.mark.uc("UC-33")
def test_a_purchase_that_the_books_have_adds_its_units_until_a_list_says_them(start, sign_in, work, model, read_files):
    app = broker_books(start, sign_in, work, model, JANUARY_BANK)
    upload(app, "list.csv", of_account("1111", "2026-01-31", TEN))
    read_files(app)
    booked(app)

    # No statement has the money yet: the units are there at the 150 of the list, no money moved, and it says so.
    trade(app, "QZM", "BUY", "2026-02-10", "10", "160")
    assert units_on(app, "2026-02-28") == {"QZM": 20} and worth(app) == 8000
    assert report(app, "balance-sheet", as_of_date="2026-02-28")["trades_to_reconcile"] == 1
    assert typed_of(app) == [("2026-02-10", True)]
    # One of before the list is in it.
    trade(app, "QZM", "BUY", "2026-01-15", "10", "100")
    assert typed_of(app) == [("2026-02-10", True), ("2026-01-15", False)]

    upload(app, "february.csv", FEBRUARY_BANK)
    read_files(app)
    booked(app)
    assert typed_of(app) == [("2026-02-10", False), ("2026-01-15", False)]
    # 3400 of money and twenty units at the 150 of the list.
    assert units_on(app, "2026-02-28") == {"QZM": 20} and worth(app) == 6400
    assert units_on(app, "2026-02-09") == {"QZM": 10} and worth(app, "2026-02-09") == 6500

    upload(app, "later.csv", of_account("1111", "2026-02-28", "QZM,Quartz Meadow Fund,20,155.00,3100.00,SGD"))
    read_files(app)
    booked(app)
    assert units_on(app, "2026-02-28") == {"QZM": 20} and worth(app) == 6500


@pytest.mark.uc("UC-33")
def test_a_purchase_that_says_what_paid_it_moves_that_money_once(start, sign_in, work, model, read_files):
    app = broker_books(start, sign_in, work, model, JANUARY_BANK)
    upload(app, "list.csv", of_account("1111", "2026-01-31", TEN))
    read_files(app)
    booked(app)
    [bank] = [of["id"] for of in app.get("/accounts").json()["items"] if of["nature"] == "bank"]

    purchase = trade(app, "QZM", "BUY", "2026-02-10", "10", "160", cash_account_id=bank)
    assert typed_of(app) == [("2026-02-10", False)]
    assert units_on(app, "2026-02-28") == {"QZM": 20} and worth(app) == 6400
    assert app.delete(f"/trades/{purchase}").status_code == 204
    assert units_on(app, "2026-02-28") == {"QZM": 10} and worth(app) == 6500

    # The statement comes after the word, and its row is that movement.
    purchase = trade(app, "QZM", "BUY", "2026-02-10", "10", "160", cash_account_id=bank)
    upload(app, "february.csv", FEBRUARY_BANK)
    read_files(app)
    booked(app)
    assert units_on(app, "2026-02-28") == {"QZM": 20} and worth(app) == 6400
    # And before it.
    assert app.delete(f"/trades/{purchase}").status_code == 204
    trade(app, "QZM", "BUY", "2026-02-10", "10", "160", cash_account_id=bank)
    assert units_on(app, "2026-02-28") == {"QZM": 20} and worth(app) == 6400

    # A sale of them says where its money went: the units go, and the money is there with what it gained.
    trade(app, "QZM", "SELL", "2026-03-10", "5", "170", cash_account_id=bank)
    assert units_on(app, "2026-03-31") == {"QZM": 15} and worth(app, "2026-03-31") == 6500
    assert units_on(app, "2026-02-28") == {"QZM": 20} and worth(app) == 6400

    dollars = {"symbol": "QZM", "side": "BUY", "day": "2026-02-10", "units": "1", "price": "1", "currency": "USD"}
    assert app.post("/trades", json=dollars | {"cash_account_id": bank}).status_code == 422


@pytest.mark.uc("UC-33")
def test_a_price_with_more_places_than_money_moves_what_the_bank_moves(start, sign_in, work, model, read_files):
    app = broker_books(start, sign_in, work, model, JANUARY_BANK)
    upload(app, "list.csv", of_account("1111", "2026-01-31", TEN))
    # 10.5 units at 9.523 are 99.9915, and the bank takes 99.99.
    upload(app, "february.csv", FEBRUARY_BANK.replace(b"-1600.00", b"-99.99").replace(b"3400.00", b"4900.01"))
    read_files(app)
    booked(app)
    [bank] = [of["id"] for of in app.get("/accounts").json()["items"] if of["nature"] == "bank"]
    trade(app, "QZM", "BUY", "2026-02-10", "10.5", "9.523", cash_account_id=bank)
    assert typed_of(app) == [("2026-02-10", False)]
    assert units_on(app, "2026-02-28") == {"QZM": Decimal("20.5")}
    # The money left once: 4900.01 in the bank, and 20.5 units at the list's 150.
    assert worth(app) == Decimal("7975.01")


@pytest.mark.uc("UC-33")
def test_a_purchase_paid_before_its_broker_had_a_list_is_not_counted_beside_it(start, sign_in, work, model, read_files):
    app = broker_books(start, sign_in, work, model, JANUARY_BANK)
    read_files(app)
    booked(app)
    [bank] = [of["id"] for of in app.get("/accounts").json()["items"] if of["nature"] == "bank"]
    trade(app, "QZN", "BUY", "2026-02-10", "10", "100", cash_account_id=bank)
    # 4000 of money, the 1000 that was paid, and the 500 of the January purchase.
    assert worth(app) == 5500

    upload(app, "list.csv", of_account("1111", "2026-02-28", "QZN,Quartz Nook Fund,10,110.00,1100.00,SGD"))
    read_files(app)
    booked(app)
    assert units_on(app, "2026-02-28") == {"QZN": 10} and worth(app) == 5100


@pytest.mark.uc("UC-33")
def test_a_purchase_paid_from_the_brokers_own_money_is_replaced_once_by_its_list(
    start, sign_in, work, model, read_files
):
    app = broker_books(start, sign_in, work, model, JANUARY_BANK)
    # The account with the money is the broker's: its list carries the same number.
    upload(app, "list.csv", of_account("333", "2026-01-31", TEN))
    read_files(app)
    booked(app)
    [broker] = [of["id"] for of in app.get("/accounts").json()["items"] if of["nature"] == "bank"]

    # One that is like it but says no account does not take its movement: it is to reconcile, and no money moved for it.
    trade(app, "QZM", "BUY", "2026-02-09", "10", "160")
    trade(app, "QZM", "BUY", "2026-02-10", "10", "160", cash_account_id=broker)
    assert typed_of(app) == [("2026-02-10", False), ("2026-02-09", True)]
    assert units_on(app, "2026-02-28") == {"QZM": 30} and worth(app) == 7900

    upload(app, "later.csv", of_account("333", "2026-02-28", "QZM,Quartz Meadow Fund,20,155.00,3100.00,SGD"))
    read_files(app)
    booked(app)
    assert units_on(app, "2026-02-28") == {"QZM": 20} and worth(app) == 6500
    trade(app, "QZM", "SELL", "2026-03-10", "5", "170", cash_account_id=broker)
    # 4250 of money and fifteen units at the 155 of the list.
    assert units_on(app, "2026-03-31") == {"QZM": 15} and worth(app, "2026-03-31") == 6575


@pytest.mark.uc("UC-33")
def test_a_purchase_stays_beside_a_list_that_says_no_units(start, sign_in, work, model, read_files):
    model.sees = lambda pictures: statement(
        ("2026-01-01", "2026-01-31"), cash("0.00", "0.00"), [], [holding("QZM", None, None, "1500.00")]
    )
    app = broker_books(start, sign_in, work, model, JANUARY_BANK)
    upload(app, "pelican.png", picture(101))
    upload(app, "february.csv", FEBRUARY_BANK)
    read_files(app)
    booked(app)
    trade(app, "QZM", "BUY", "2026-02-10", "10", "160")

    # 3400 of money, the value that the list says, what was paid since, and January's 500 that names no broker.
    assert worth(app) == 7000


def meadow(day: str, *lines: str) -> bytes:
    head = f"Holdings of,555-000-6666,As of,{day}\nSymbol,Name,Units,Price,Market Value,Currency\n"
    return (head + "".join(f"{line}\n" for line in lines)).encode()


@pytest.mark.uc("UC-33")
def test_a_holding_has_its_open_and_disposed_lots_as_of_a_day(start, sign_in, work, model, read_files):
    model.says("Holdings of", HOLDINGS)
    app = sign_in(start())
    work(**model.settings)
    fund, kite = "QZM,Quartz Meadow Fund,15,150.00,2250.00,SGD", "QZK,Quartz Kite Fund,3,10.00,30.00,SGD"
    for name, content in (("jan.csv", meadow("2026-01-31", fund, kite)), ("mar.csv", meadow("2026-03-31", kite))):
        upload(app, name, content)
        read_files(app)
    booked(app)
    trade(app, "QZM", "BUY", "2026-01-05", "10", "100")
    trade(app, "QZM", "BUY", "2026-01-20", "5", "120")
    trade(app, "QZM", "SELL", "2026-03-10", "12", "150")
    # One that no list shows: bought and sold again.
    trade(app, "QZT", "BUY", "2026-01-05", "2", "10")
    trade(app, "QZT", "SELL", "2026-02-05", "2", "15")

    def lots(day: str) -> tuple[list, list]:
        found = app.get("/trades", params={"as_of_date": day}).json()
        held = [(of["symbol"], of["day"], Decimal(of["units"]), Decimal(of["cost"])) for of in found["lots"]]
        sold = [
            (of["symbol"], of["acquired"], of["sold"], *(Decimal(of[key]) for key in ("units", "cost", "gain")))
            for of in found["sold"]
        ]
        return held, sold

    assert lots("2026-02-28") == (
        [("QZM", "2026-01-05", 10, 1000), ("QZM", "2026-01-20", 5, 600)],
        [("QZT", "2026-01-05", "2026-02-05", 2, 20, 10)],
    )
    assert lots("2026-03-31") == (
        [("QZM", "2026-01-20", 3, 360)],
        [("QZT", "2026-01-05", "2026-02-05", 2, 20, 10), ("QZM", "2026-01-05", "2026-03-10", 12, 1240, 560)],
    )
    first = app.get("/trades", params={"as_of_date": "2026-03-31"}).json()["sold"][1]
    assert (Decimal(first["proceeds"]), first["days"]) == (1800, 64)

    def disposed(day: str) -> list[tuple]:
        found = report(app, "holdings", as_of_date=day, include_disposed="true")["disposed"]
        return [(of["symbol"], Decimal(of["units"]), of["acquired"], of["disposed"]) for of in found]

    assert disposed("2026-01-31") == []
    assert disposed("2026-02-28") == [("QZT", 2, "2026-01-05", "2026-02-05")]
    assert disposed("2026-03-31") == [
        ("QZM", 15, "2026-01-05", "2026-03-10"),
        ("QZT", 2, "2026-01-05", "2026-02-05"),
    ]
    assert report(app, "holdings", as_of_date="2026-03-31")["disposed"] == []


@pytest.mark.uc("UC-33")
def test_a_sale_of_units_that_no_money_was_seen_to_buy_leaves_the_broker_account_at_nothing(
    start, sign_in, work, model, read_files
):
    model.says("Holdings of", HOLDINGS)
    app = sign_in(start())
    work(**model.settings)
    lines = ("QZM,Quartz Meadow Fund,10,150.00,1500.00,SGD", "QZT,Quartz Tern Fund,2,15.00,30.00,SGD")
    upload(app, "list.csv", meadow("2026-01-31", *lines))
    read_files(app)
    booked(app)
    drawer = app.post("/accounts", json={"name": "Cash in the drawer", "type": "asset", "currency": "SGD"}).json()
    # The purchase says nothing paid it; the sales pay into the drawer. No purchase of the second fund is typed.
    trade(app, "QZM", "BUY", "2026-01-05", "10", "100")
    trade(app, "QZM", "SELL", "2026-02-10", "4", "120", cash_account_id=drawer["id"])
    trade(app, "QZT", "SELL", "2026-02-12", "2", "15", cash_account_id=drawer["id"])

    def balances() -> list[tuple]:
        """Of each account of assets: what it is, and its balance."""
        return sorted(
            (str(of["nature"]), sum(Decimal(each["amount"]) for each in of["balances"]))
            for of in app.get("/accounts").json()["items"]
            if of["type"] == "asset" and of["balances"]
        )

    def sheet() -> dict[str, Decimal]:
        found = report(app, "balance-sheet", as_of_date="2026-02-28")
        assert found["is_balanced"] and Decimal(found["equation_delta"]) == 0, found
        return {of["name"]: Decimal(of["amount"]) for of in found["assets"] + found["equity"] if Decimal(of["amount"])}

    # What was sold took its cost out of what was never put in: that comes from the opening balances, 400 of the first
    # fund, and all that the second brought, of which no cost is known. The broker's account ends at nothing.
    assert balances() == [("None", 510), ("investment", 0)]  # the drawer is of no kind
    expected = {"Cash in the drawer": 510, "Harbour Brokers 6666 holdings": 900, "Opening balances": 430}
    assert sheet() == expected
    income = report(app, "income-statement", start_date="2026-01-01", end_date="2026-02-28")["income"]
    assert lines_of(income) == [("Income - Realized Capital Gains", "SGD", 80, 80)]

    # A later list shows the sales already, and the net worth is the same.
    upload(app, "later.csv", meadow("2026-02-28", "QZM,Quartz Meadow Fund,6,150.00,900.00,SGD"))
    read_files(app)
    booked(app)
    assert sheet() == expected
    assert balances() == [("None", 510), ("investment", 0)]  # the drawer is of no kind


@pytest.mark.uc("UC-33")
def test_units_noted_by_hand_are_a_holding_at_the_latest_price_without_any_list(start, sign_in, rates):
    rates.closes["USDCNY"] = "7.00"
    app = sign_in(start(**rates.settings))
    assert app.patch("/settings", json={"base_currency": "CNY"}).status_code == 200
    made = app.post("/accounts", json={"name": "Dollar cash", "type": "asset", "currency": "USD"})
    assert made.status_code == 201, made.text
    cash = made.json()["id"]
    opening = {"day": "2025-12-31", "balances": {cash: "5000"}}
    assert app.put("/accounts/opening-balances", json=opening).status_code == 204
    # One says no account; the other says the account that paid it, which no list is of.
    trade(app, "ZZCC", "BUY", "2026-01-05", "10", "100", currency="USD")
    trade(app, "ZZDD", "BUY", "2026-01-05", "10", "100", currency="USD", account_id=cash, cash_account_id=cash)

    def state(symbol: str, price: str) -> None:
        said = {"symbol": symbol, "day": "2026-01-30", "currency": "USD", "price": price}
        assert app.put("/prices", json=said).status_code == 204

    def holds() -> dict[str, tuple]:
        found = report(app, "holdings", as_of_date="2026-01-31")["holdings"]
        return {of["symbol"]: tuple(Decimal(of[key]) for key in ("units", "value", "cost", "gain")) for of in found}

    def sheet() -> dict:
        found = report(app, "balance-sheet", as_of_date="2026-01-31")
        assert found["is_balanced"] and Decimal(found["equation_delta"]) == 0, found
        return found

    def invested() -> Decimal:
        lines = [of for of in sheet()["assets"] if of["name"] != "Dollar cash"]
        return sum(Decimal(of["native_amount"]) for of in lines)

    # A new security is at the price of the purchase until there is a later one.
    assert holds() == {"ZZCC": (10, 1000, 1000, 0), "ZZDD": (10, 1000, 1000, 0)}
    assert invested() == 2000
    state("ZZCC", "150")
    state("ZZDD", "150")
    assert holds() == {"ZZCC": (10, 1500, 1000, 3500), "ZZDD": (10, 1500, 1000, 3500)}  # the gain in yuan
    assert invested() == 3000
    # 4000 of money and 3000 of units, in dollars.
    assert Decimal(sheet()["net_assets"]) == 7000 * 7
    listed = report(app, "holdings", as_of_date="2026-01-31")["holdings"]
    assert [(of["file_id"], of["price_source"]) for of in listed] == [(None, "typed")] * 2

    # What is sold of them is gone, and what is left keeps its cost.
    trade(app, "ZZDD", "SELL", "2026-01-20", "4", "120", currency="USD", cash_account_id=cash)
    assert holds() == {"ZZCC": (10, 1500, 1000, 3500), "ZZDD": (6, 900, 600, 2100)}
    assert invested() == 2400
    assert Decimal(sheet()["net_assets"]) == (4480 + 2400) * 7

    # A close that is fetched prices them too.
    rates.closes["ZZCC"], rates.currencies["ZZCC"] = "200", "USD"
    assert app.post("/prices/fetch").status_code == 200
    today = report(app, "holdings", as_of_date=date.today().isoformat())["holdings"]
    assert {of["symbol"]: Decimal(of["price"]) for of in today}["ZZCC"] == 200
    # A package has them too, though no file is behind them.
    kept = app.post("/reports/packages", json={"start_date": "2026-01-01", "end_date": "2026-01-31"})
    assert kept.status_code == 201, kept.text
    assert [of["file_id"] for of in kept.json()["document"]["holdings"]["holdings"]] == [None, None]


@pytest.mark.uc("UC-33", "UC-45")
def test_all_the_money_of_a_sale_is_under_investment_trades_in_the_cash_flow(start, sign_in, rates):
    rates.closes["USDCNY"] = "7.00"
    app = sign_in(start(**rates.settings))
    assert app.patch("/settings", json={"base_currency": "CNY"}).status_code == 200
    cash = app.post(
        "/accounts", json={"name": "Dollar cash", "type": "asset", "currency": "USD", "kind": "bank"}
    ).json()["id"]
    opening = {"day": "2025-12-31", "balances": {cash: "5000"}}
    assert app.put("/accounts/opening-balances", json=opening).status_code == 204
    paid = {"currency": "USD", "cash_account_id": cash}
    trade(app, "ZZEE", "BUY", "2026-01-05", "10", "100", **paid)
    trade(app, "ZZEE", "SELL", "2026-01-20", "4", "120", **paid)  # gains 80
    trade(app, "ZZEE", "SELL", "2026-01-21", "1", "80", **paid)  # loses 20

    january = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
    flow = report(app, "cash-flow", **january)
    assert sorted((of["description"], Decimal(of["amount"])) for of in flow["lines"]) == [
        ("Investing › Investment trades", -7000),
        ("Investing › Investment trades", (480 + 80) * 7),
    ]
    assert flow["cash_bridge"]["reconciles"]
    # The income statement keeps what was gained as income of the investments.
    income = report(app, "income-statement", **january)["income"]
    assert [(of["category"], Decimal(of["amount"])) for of in income] == [("INVESTMENT_INCOME", 60 * 7)]
