"""Broker statements go in, and what they print as held is in the holdings report and once in the balance sheet.
Every name, symbol and number is invented. The expected figures are the arithmetic of the statements below."""

import io
from decimal import Decimal

import pytest
from household_books import accounts_of, booked, report
from PIL import Image
from test_csv import headers_of, upload

# Exports of a broker's holdings: two accounts of one broker, and the first of them again a month later.
MARCH_FIRST = (
    b"Holdings of,555-000-1111,As of,2026-03-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency\n"
    b"QZX,Quartz Index Fund,10,500.00,5000.00,SGD\n"
    b"QZY,Quartz Bond Fund,40,25.00,,SGD\n"
    b"QZW,Quartz Warrant,7,,,SGD\n"
    b"Total,,,,6000.00,\n"
)
MARCH_SECOND = (
    b"Holdings of,555-000-2222,As of,2026-03-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency\n"
    b"QZX,Quartz Index Fund,4,500.00,2000.00,SGD\n"
    b",Harbour Money Fund,1000.5,1.00,1000.50,SGD\n"
)
APRIL_FIRST = (
    b"Holdings of,555-000-1111,As of,2026-04-30\n"
    b"Symbol,Name,Units,Price,Market Value,Currency\n"
    b"QZX,Quartz Index Fund,10,520.00,5200.00,SGD\n"
)
COLUMNS = {"symbol": 0, "name": 1, "units": 2, "price": 3, "value": 4}
EXPORT = {
    "header_line": 1,
    "currency_column": 5,
    "account_cell": [0, 1],
    "institution": "Harbour Brokers",
    "holdings": COLUMNS | {"date_cell": [0, 3]},
}


def total_assets(app, day: str) -> Decimal:
    sheet = report(app, "balance-sheet", as_of_date=day)
    assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet
    return Decimal(sheet["total_assets"])


def held(app, day: str) -> list[tuple]:
    """The holdings of a day: account, symbol or name, units, value in the base currency, day of the list."""
    return [
        (
            of["account"],
            of["symbol"] or of["name"],
            Decimal(of["units"]),
            None if of["amount"] is None else Decimal(of["amount"]),
            of["statement_date"],
        )
        for of in report(app, "holdings", as_of_date=day)["holdings"]
    ]


def state(app, price: str, symbol: str, day: str) -> None:
    body = {"symbol": symbol, "day": day, "currency": "SGD", "price": price}
    assert app.put("/prices", json=body).status_code == 204


@pytest.mark.uc("UC-32")
def test_the_latest_list_of_each_account_is_what_is_held_and_a_newer_price_wins(
    start, sign_in, work, model, read_files
):
    model.says("Holdings of", EXPORT)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    # The later month first: the older list, uploaded after it, adds nothing to it.
    for name, content in (("april.csv", APRIL_FIRST), ("march-2.csv", MARCH_SECOND), ("march-1.csv", MARCH_FIRST)):
        upload(app, name, content)
        read_files(app)
    booked(app)

    first, second = "Harbour Brokers 1111", "Harbour Brokers 2222"
    march = [
        (first, "QZW", 7, None, "2026-03-31"),  # no price and no value: it is held, and in no total
        (first, "QZX", 10, Decimal("5000"), "2026-03-31"),
        (first, "QZY", 40, Decimal("1000"), "2026-03-31"),  # units times price
        (second, "Harbour Money Fund", Decimal("1000.5"), Decimal("1000.50"), "2026-03-31"),
        (second, "QZX", 4, Decimal("2000"), "2026-03-31"),
    ]
    assert held(app, "2026-03-31") == march
    assert total_assets(app, "2026-03-31") == Decimal("9000.50")
    # In April the first account lists one fund only: the others of that account are gone, the second is as it was.
    april = [(first, "QZX", 10, Decimal("5200"), "2026-04-30"), *march[3:]]
    assert held(app, "2026-04-30") == april
    assert total_assets(app, "2026-04-30") == Decimal("8200.50")
    assert held(app, "2026-02-28") == [] and total_assets(app, "2026-02-28") == 0

    assert [of["confirmed"] for of in report(app, "holdings", as_of_date="2026-03-31")["holdings"]] == [
        False,
        True,
        True,
        True,
        True,
    ]
    assert {account["nature"] for account in accounts_of(app).values()} == {"investment"}
    assert headers_of(app)["march-1.csv"] == [("1111", "Harbour Brokers", False, [])]

    # A price newer than the list wins; one older than the list of an account does not, on that account.
    state(app, "600.00", "qzx", "2026-04-15")
    assert held(app, "2026-04-20") == [
        (first, "QZW", 7, None, "2026-03-31"),
        (first, "QZX", 10, Decimal("6000"), "2026-03-31"),
        march[2],
        march[3],
        (second, "QZX", 4, Decimal("2400"), "2026-03-31"),
    ]
    assert total_assets(app, "2026-04-20") == Decimal("10400.50")
    assert held(app, "2026-04-30") == [april[0], april[1], (second, "QZX", 4, Decimal("2400"), "2026-03-31")]
    assert total_assets(app, "2026-04-30") == Decimal("8600.50")
    # On the day of the list itself, what a person says wins.
    state(app, "530.00", "QZX", "2026-04-30")
    assert total_assets(app, "2026-04-30") == Decimal("8420.50")  # 10 and 4 at 530, and the money fund

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert held(other, "2026-04-30") == [] and total_assets(other, "2026-04-30") == 0
    # One who holds the same sees the printed prices: what the first user stated is not theirs.
    upload(other, "march-1.csv", MARCH_FIRST)
    read_files(other)
    booked(other)
    assert held(other, "2026-04-30") == march[:3]
    assert total_assets(other, "2026-04-30") == Decimal("6000")


# The same kind of export with what was paid. The second account does not say it for its holding.
PAID = (
    b"Holdings of,555-000-3333,As of,2026-03-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency,Cost\n"
    b"QZX,Quartz Index Fund,10,500.00,5000.00,SGD,4000.00\n"
    b"QZY,Quartz Bond Fund,40,25.00,1000.00,SGD,1200.00\n"
    b"QZU,Quartz Harbour Fund,2,100.00,200.00,USD,150.00\n"
)
NOT_SAID = (
    b"Holdings of,555-000-4444,As of,2026-03-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency,Cost\n"
    b"QZW,Quartz Warrant,7,3.00,21.00,SGD,\n"
)


def gains(app, day: str) -> tuple[list[tuple], list]:
    """Each holding of a day with its cost in the base currency and its unrealized gain, and the totals."""
    found = report(app, "holdings", as_of_date=day)
    each = [
        (
            of["symbol"],
            *(
                None if of[key] is None else Decimal(of[key])
                for key in ("amount", "cost_amount", "gain", "gain_percent")
            ),
        )
        for of in found["holdings"]
    ]
    totals = [found[key] for key in ("total_cost", "total_gain", "total_gain_percent")]
    return each, [None if of is None else Decimal(of) for of in totals] + [found["without_cost"]]


@pytest.mark.uc("UC-35")
def test_a_holding_with_a_known_cost_shows_what_it_has_gained_and_a_stated_price_moves_it(
    start, sign_in, work, model, rates, read_files
):
    model.says("Holdings of", EXPORT | {"holdings": COLUMNS | {"date_cell": [0, 3], "cost": 6}})
    rates.closes["USDSGD"] = "2"
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload(app, "paid.csv", PAID)
    read_files(app)
    booked(app)

    printed = [
        ("QZU", 400, 300, 100, Decimal("33.33")),
        ("QZX", 5000, 4000, 1000, 25),
        ("QZY", 1000, 1200, -200, Decimal("-16.67")),
    ]
    assert gains(app, "2026-03-31") == (printed, [5500, 900, Decimal("16.36"), 0])
    # A newer price of a person moves the gain, not the cost; in another currency than the cost, each at its rate.
    state(app, "600.00", "QZX", "2026-04-15")
    said = {"symbol": "QZY", "day": "2026-04-15", "currency": "USD", "price": "20"}
    assert app.put("/prices", json=said).status_code == 204
    april = [printed[0], ("QZX", 6000, 4000, 2000, 50), ("QZY", 1600, 1200, 400, Decimal("33.33"))]
    assert gains(app, "2026-04-30") == (april, [5500, 2500, Decimal("45.45"), 0])
    assert gains(app, "2026-03-31") == (printed, [5500, 900, Decimal("16.36"), 0])

    # A holding whose cost no file says has no gain, and a total over an unknown cost is unknown.
    upload(app, "not-said.csv", NOT_SAID)
    read_files(app)
    booked(app)
    each, totals = gains(app, "2026-04-30")
    assert each == [*april, ("QZW", 21, None, None, None)]
    assert totals == [None, None, None, 1]


def picture(width: int) -> bytes:
    """A blank picture that the stand-in model can tell from the others by its width."""
    out = io.BytesIO()
    Image.new("RGB", (width, 200), "white").save(out, "PNG")
    return out.getvalue()


def line(day: str, text: str, amount: str, way: str) -> dict:
    return {"date": day, "description": text, "amount": amount, "direction": way, "currency": "SGD"}


def cash(opening: str, closing: str) -> dict:
    return {"opening_balance": opening, "closing_balance": closing}


def statement(month: tuple[str, str], balances: dict, rows: list[dict], holdings: list[dict] | None) -> dict:
    """What a model reads on a monthly statement of a broker: rows, the printed balances, and what is held."""
    entry = {
        "account_number": "440017",
        "currency": "SGD",
        **balances,
        "transactions": rows,
        "holdings": holdings,
        "holdings_date": month[1],
    }
    return {
        "institution": "Pelican Securities",
        "period_start": month[0],
        "period_end": month[1],
        "accounts": [entry],
    }


def holding(symbol: str, units: str, price: str, value: str) -> dict:
    return {"symbol": symbol, "units": units, "price": price, "value": value, "currency": "SGD"}


STATEMENTS = {
    101: statement(
        ("2026-03-01", "2026-03-31"),
        cash("1010.00", "350.00"),
        [line("2026-03-04", "BUY ES3 200", "700.00", "OUT"), line("2026-03-20", "A17U DISTRIBUTION", "40.00", "IN")],
        [holding("ES3", "500", "3.52", "1760.00"), holding("A17U", "400", "2.70", "1080.00")],
    ),
    # No list in this month: what is held is March's, and what was traded since, at cost.
    102: statement(
        ("2026-04-01", "2026-04-30"),
        cash("350.00", "80.00"),
        [line("2026-04-10", "BUY A17U 100", "270.00", "OUT")],
        None,
    ),
    103: statement(
        ("2026-05-01", "2026-05-31"),
        cash("80.00", "80.00"),
        [],
        [holding("ES3", "500", "3.60", "1800.00"), holding("A17U", "500", "2.80", "1400.00")],
    ),
}
SAID = {"BUY ES3": "INVESTMENT_TRADE", "BUY A17U": "INVESTMENT_TRADE", "A17U DISTRIBUTION": "INVESTMENT_INCOME"}


def judges(payers: list[dict]) -> list[dict]:
    return [
        {
            "index": payer["index"],
            "category": next(category for text, category in SAID.items() if payer["text"].startswith(text)),
            "why": "as printed",
        }
        for payer in payers
    ]


@pytest.mark.uc("UC-32")
def test_holdings_and_cash_of_a_broker_are_the_assets_once(start, sign_in, work, model, read_files):
    model.sees = lambda pictures: STATEMENTS[Image.open(io.BytesIO(pictures[0])).width]
    model.judges = judges
    app = sign_in(start())
    work(**model.settings)
    for width in (103, 101, 102):
        upload(app, f"pelican-{width}.png", picture(width))
    assert {item["stage"] for item in read_files(app).values()} == {"read"}
    booked(app)

    def assets(day: str) -> dict[str, Decimal]:
        sheet = report(app, "balance-sheet", as_of_date=day)
        assert sheet["is_balanced"], sheet
        return {of["name"]: Decimal(of["amount"]) for of in sheet["assets"]}

    cash, securities = "Pelican Securities 0017", "Pelican Securities 0017 holdings"
    # What March's rows paid is in March's list, so it does not stand beside it.
    assert assets("2026-03-31") == {cash: Decimal("350"), securities: Decimal("2840")}
    assert total_assets(app, "2026-03-31") == Decimal("3190")
    assert assets("2026-04-30") == {cash: Decimal("80"), securities: Decimal("2840"), "Investments": Decimal("270")}
    assert total_assets(app, "2026-04-30") == Decimal("3190")
    assert assets("2026-05-31") == {cash: Decimal("80"), securities: Decimal("3200")}

    sheet = report(app, "balance-sheet", as_of_date="2026-03-31")
    # The cash before March is the printed opening balance.
    assert [Decimal(of["amount"]) for of in sheet["equity"]] == [Decimal("1010")]
    assert Decimal(sheet["investment_gain_loss"]) == Decimal("2140")  # the list, less what March paid
    income = report(app, "income-statement", start_date="2026-03-01", end_date="2026-05-31")
    assert (Decimal(income["total_income"]), Decimal(income["total_expenses"])) == (40, 0)
    flow = report(app, "cash-flow", start_date="2026-03-01", end_date="2026-05-31")
    assert Decimal(flow["summary"]["investing_activities"]) == Decimal("-930")  # the two purchases, and the 40
    assert flow["cash_bridge"]["reconciles"]


BANK_LINES = (
    b"date,details,amount,account\n"
    b"2026-03-02,SALARY ACME,10000.00,555000999999\n"
    b"2026-03-05,TRANSFER TO HARBOUR BROKERS,-6000.00,555000999999\n"
    b"2026-04-02,HARBOUR BROKERS PTE LTD UNIT PURCHASE,-500.00,555000999999\n"
    b"2026-05-04,TRANSFER TO HARBOUR BROKERS,-300.00,555000999999\n"
)
BANK_LAYOUT = {
    "header_line": 0,
    "date": 0,
    "description": [1],
    "amount": 2,
    "account_column": 3,
    "institution": "Ferry Bank",
    "currency": "SGD",
}


def judges_the_bank(payers: list[dict]) -> list[dict]:
    said = {"SALARY": "SALARY", "TRANSFER": "TRANSFER", "HARBOUR": "INVESTMENT_TRADE"}
    return [
        {"index": payer["index"], "category": said[payer["text"].split()[0]], "why": "as printed"} for payer in payers
    ]


@pytest.mark.uc("UC-32")
def test_money_sent_to_a_broker_that_only_lists_holdings_is_not_held_beside_them(
    start, sign_in, work, model, read_files
):
    model.says("Holdings of", EXPORT)
    model.says("date,details", BANK_LAYOUT)
    model.says("TRANSFER TO HARBOUR", BANK_LAYOUT)
    model.judges = judges_the_bank
    app = sign_in(start())
    work(**model.settings)
    for name, content in (("bank.csv", BANK_LINES), ("march.csv", MARCH_FIRST), ("april.csv", APRIL_FIRST)):
        upload(app, name, content)
    read_files(app)
    booked(app)

    def assets(day: str) -> dict[str, Decimal]:
        sheet = report(app, "balance-sheet", as_of_date=day)
        assert sheet["is_balanced"], sheet
        return {of["name"]: Decimal(of["amount"]) for of in sheet["assets"]}

    bank, sent, held_there = "Ferry Bank 9999", "Harbour Brokers 1111", "Harbour Brokers 1111 holdings"
    # What went to the broker up to the day of its list is in the list.
    assert assets("2026-03-31") == {bank: 4000, held_there: 6000}
    # What went since stands at what was sent, until a list covers it.
    assert assets("2026-04-15") == {bank: 3500, sent: 500, held_there: 6000}
    assert assets("2026-04-30") == {bank: 3500, held_there: 5200}
    assert assets("2026-05-31") == {bank: 3200, sent: 300, held_there: 5200}
    income = report(app, "income-statement", start_date="2026-03-01", end_date="2026-05-31")
    assert (Decimal(income["total_income"]), Decimal(income["total_expenses"])) == (10000, 0)

    # A person names an account of their own for one of these payments: their word wins over the broker's name.
    [april] = [of["id"] for of in app.get("/source-rows").json()["items"] if "UNIT PURCHASE" in of["text"]]
    word = {"row_id": april, "category": "INVESTMENT_TRADE", "account": "Private fund"}
    assert app.put("/judgements", json={"items": [word]}).status_code == 204
    assert assets("2026-04-15") == {bank: 3500, "Private fund": 500, held_there: 6000}


# A list in US dollars, and a later one of the same account that names neither the account nor the currency.
MARCH_DOLLARS = (
    b"Holdings of,555-000-1111,As of,2026-03-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency\n"
    b"QZX,Quartz Index Fund,10,500.00,5000.00,USD\n"
    b"QZY,Quartz Bond Fund,40,25.00,1000.00,USD\n"
)
APRIL_UNNAMED = (
    b"Positions on,2026-04-30\nSymbol,Name,Units,Price,Market Value\nQZX,Quartz Index Fund,12,520.00,6240.00\n"
)
UNNAMED = {"header_line": 1, "holdings": COLUMNS | {"date_cell": [0, 1]}}


@pytest.mark.uc("UC-32")
def test_a_list_that_a_person_says_is_of_a_broker_account_replaces_its_older_one(
    start, sign_in, work, model, read_files
):
    model.says("Holdings of", EXPORT)
    model.says("Positions on", UNNAMED)
    app = sign_in(start())
    work(**model.settings)
    upload(app, "march.csv", MARCH_DOLLARS)
    read_files(app)
    booked(app)
    [broker] = accounts_of(app).values()
    said = app.post("/files", files={"file": ("april.csv", APRIL_UNNAMED)}, data={"account_id": broker["id"]})
    assert said.status_code == 201, said.text
    read_files(app)
    booked(app)

    found = report(app, "holdings", as_of_date="2026-04-30")["holdings"]
    assert [(of["account"], of["symbol"], Decimal(of["units"]), of["currency"]) for of in found] == [
        ("Harbour Brokers 1111", "QZX", 12, "USD")
    ]


@pytest.mark.uc("UC-32")
@pytest.mark.parametrize("opening", [{}, {"opening_balance": "1010.00"}], ids=["closing-only", "with-an-opening"])
def test_the_total_of_a_broker_account_printed_as_its_balance_is_not_cash(
    start, sign_in, work, model, read_files, opening
):
    # The statement prints the total of the account, cash of 350 and holdings of 2840, where a bank prints its balance.
    printed = statement(
        ("2026-03-01", "2026-03-31"),
        opening | {"closing_balance": "3190.00"},
        [line("2026-03-04", "BUY ES3 200", "700.00", "OUT"), line("2026-03-20", "A17U DISTRIBUTION", "40.00", "IN")],
        [holding("ES3", "500", "3.52", "1760.00"), holding("A17U", "400", "2.70", "1080.00")],
    )
    model.sees = lambda pictures: printed
    model.judges = judges
    app = sign_in(start())
    work(**model.settings)
    upload(app, "pelican.png", picture(101))
    read_files(app)
    booked(app)

    sheet = report(app, "balance-sheet", as_of_date="2026-03-31")
    assert sheet["is_balanced"], sheet
    # No printed figure is cash: the holdings, and what the rows moved.
    assets = {of["name"]: Decimal(of["amount"]) for of in sheet["assets"]}
    assert assets == {"Pelican Securities 0017 holdings": 2840, "Pelican Securities 0017": -660}


# What a list says of each security: its sector and its country or region, or nothing.
CLASSIFIED = (
    b"Holdings of,555-000-7777,As of,2026-03-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency,Sector,Region\n"
    b"QZV,Quartz Chip Fund,1,1000.00,1000.00,SGD,Technology,\n"
    b"QZX,Quartz Index Fund,10,500.00,5000.00,SGD,technology,United States\n"
    b"QZY,Quartz Bond Fund,40,25.00,1000.00,SGD,,Singapore\n"
)
CLASSIFIED_LAYOUT = EXPORT | {"holdings": COLUMNS | {"date_cell": [0, 3], "sector": 6, "geography": 7}}


@pytest.mark.uc("UC-38")
def test_what_is_held_is_shared_out_by_the_sector_and_the_country_that_the_lists_say(
    start, sign_in, work, model, read_files
):
    of_pages = {"sector": "Energy", "geography": "Singapore"}
    model.sees = lambda pictures: statement(
        ("2026-03-01", "2026-03-31"), cash("0.00", "0.00"), [], [holding("QZU", "10", "100", "1000.00") | of_pages]
    )
    model.says("Holdings of", CLASSIFIED_LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload(app, "classified.csv", CLASSIFIED)
    upload(app, "pelican.png", picture(107))
    assert {item["stage"] for item in read_files(app).values()} == {"read"}
    booked(app)

    found = report(app, "holdings", as_of_date="2026-03-31")
    assert Decimal(found["total"]) == 8000

    def shares(by: str) -> list[tuple]:
        return [
            (of["name"] and of["name"].lower(), Decimal(of["amount"]), Decimal(of["percent"]), of["count"])
            for of in found[by]
        ]

    # One name in capitals and not is one share; what no list says is a share of its own.
    assert shares("by_sector") == [("technology", 6000, 75, 2), (None, 1000, 12.5, 1), ("energy", 1000, 12.5, 1)]
    assert shares("by_geography") == [
        ("united states", 5000, 62.5, 1),
        ("singapore", 2000, 25, 2),
        (None, 1000, 12.5, 1),
    ]


@pytest.mark.uc("UC-11")
def test_the_open_list_says_which_security_is_in_no_total_and_which_account_is_of_no_kind(
    start, sign_in, work, model, read_files
):
    model.says("Holdings of", EXPORT)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    upload(app, "march.csv", MARCH_FIRST)
    booked(app)

    def open_points() -> list[tuple]:
        found = app.get("/to-confirm")
        assert found.status_code == 200, found.text
        return [(of["kind"], of["name"], of["currency"]) for of in found.json()["items"]]

    # One security of the list has neither a price nor a value.
    assert open_points() == [("holding", "QZW", None)]
    [point] = app.get("/to-confirm").json()["items"]
    assert point["file_id"] == app.get("/files").json()["items"][0]["id"]

    def account(name: str, kind: str | None, type_: str = "asset") -> str:
        body = {"name": name, "type": type_, "currency": "SGD", "kind": kind}
        made = app.post("/accounts", json=body)
        assert made.status_code == 201, made.text
        return made.json()["id"]

    deposit = account("Flat deposit", None)
    savings = account("Old savings", "bank")
    account("Untouched", None)
    assert open_points() == [("holding", "QZW", None)]  # no money is on any of them yet
    for one in (deposit, savings):
        opened = app.put("/accounts/opening-balances", json={"day": "2026-03-01", "balances": {one: "800"}})
        assert opened.status_code == 204, opened.text
    assert open_points() == [("account", "Flat deposit", "SGD"), ("holding", "QZW", None)]
    assert app.get("/to-confirm").json()["items"][0]["account_id"] == deposit

    stranger = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert stranger.get("/to-confirm").json() == {"items": []}

    # Each is gone once a person has said it.
    assert app.patch(f"/accounts/{deposit}", json={"kind": "bank"}).status_code == 204
    assert open_points() == [("holding", "QZW", None)]
    state(app, "2.00", "QZW", "2026-04-01")
    assert open_points() == []


# An export of payments that says neither a bank nor the number of its account.
UNSAID = b"Date,PayNow details,Amount\n2026-04-02,PAYNOW FROM LEE,80.00\n2026-04-03,PAYNOW NOODLE STALL,-12.00\n"
UNSAID_LAYOUT = {"header_line": 0, "date": 0, "description": [1], "amount": 2, "positive_is": "in", "currency": "SGD"}


@pytest.mark.uc("UC-02", "UC-32")
def test_money_of_an_export_that_names_no_account_does_not_go_to_a_broker_that_only_lists_securities(
    start, sign_in, work, model, read_files
):
    model.says("Holdings of", EXPORT)
    model.says("PayNow details", UNSAID_LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    for name, content in (("march.csv", MARCH_FIRST), ("paynow.csv", UNSAID)):
        upload(app, name, content)
        read_files(app)
    booked(app)

    files = {of["name"]: of["id"] for of in app.get("/files").json()["items"]}
    found = {
        of["name"]: (
            of["nature"],
            of["confirmed"],
            [Decimal(each["amount"]) for each in of["balances"]],
            of["file_ids"],
        )
        for of in accounts_of(app).values()
        if of["file_ids"]
    }
    assert found == {
        "Harbour Brokers 1111": ("investment", True, [], [files["march.csv"]]),
        "Unnamed account": ("bank", False, [Decimal("68")], [files["paynow.csv"]]),
    }


def listed_line(symbol: str, units: str, price: str, value: str, **more) -> dict:
    return {"symbol": symbol, "units": units, "price": price, "value": value, "currency": "SGD", **more}


# The second line prints 1400.00 for 40 units at 25.00, so the lines are 400.00 over the printed total too. The bond
# adds up at its price per 100 of face value, and a price of 100.00 is rounded from what makes 333.33.
LIST_OF_MARCH = {
    "institution": "Invented Brokers",
    "period_end": "2026-03-31",
    "accounts": [
        {
            "account_number": "555-000-9999",
            "holdings_date": "2026-03-31",
            "holdings_total": "7328.33",
            "holdings": [
                listed_line("QZX", "10", "500.00", "5000.00"),
                listed_line("QZY", "40", "25.00", "1400.00"),
                listed_line("QZB", "1000", "99.50", "995.00", bond=True),
                listed_line("QZR", "3.333", "100.00", "333.33"),
            ],
        }
    ],
}


@pytest.mark.uc("UC-32")
def test_a_list_of_holdings_that_does_not_add_up_is_to_confirm(start, sign_in, work, model):
    model.sees = lambda pictures: LIST_OF_MARCH
    app = sign_in(start())
    work(**model.settings)
    page = io.BytesIO()
    Image.new("RGB", (600, 800), "white").save(page, "PNG")
    file_id = upload(app, "march.png", page.getvalue())
    booked(app)

    of_line = "QZY: 40 units at 25 make SGD 1,000.00, and the list prints SGD 1,400.00."
    of_total = "The lines of the list of holdings add up to SGD 7,728.33, and it prints SGD 7,328.33 as their total."
    open_ = app.get("/to-confirm").json()["items"]
    assert [
        (of["kind"], of["name"], of["file_id"], Decimal(of["amount"]), of["day"], of["reason"]) for of in open_
    ] == [
        ("difference", "Invented Brokers 9999", file_id, 400, "2026-03-31", of_line),
        ("difference", "Invented Brokers 9999", file_id, 400, "2026-03-31", of_total),
    ]
    [header] = app.get("/file-headers").json()["items"]
    assert [(Decimal(of["difference"]), of["says"]) for of in header["holding_checks"]] == [
        (400, of_line),
        (-400, of_total),
    ]
    package = app.get("/reports/packages/status", params={"start_date": "2026-01-01", "end_date": "2026-03-31"})
    assert [of["says"] for of in package.json()["open_points"]] == [
        f"Invented Brokers 9999: {of_line}",
        f"Invented Brokers 9999: {of_total}",
    ]
    # Nothing is refused: what is held is what the list prints.
    assert [of[3] for of in held(app, "2026-03-31")] == [995, Decimal("333.33"), 5000, 1400]
    assert total_assets(app, "2026-03-31") == Decimal("7728.33")

    assert app.delete(f"/files/{file_id}").status_code == 204
    assert app.get("/to-confirm").json()["items"] == []


# Purchases that name a security and no broker. Both brokers list QZS, and "ON" is also a word.
UNNAMED_BROKER_BANK = (
    b"date,details,amount,account\n"
    b"2026-03-02,SALARY ACME,10000.00,555000999999\n"
    b"2026-03-05,BUY QZM,-1000.00,555000999999\n"
    b"2026-03-06,BUY QUARTZ QUAY FUND,-500.00,555000999999\n"
    b"2026-03-09,BUY QZS,-300.00,555000999999\n"
    b"2026-03-10,BUY UNITS ON MARKET,-200.00,555000999999\n"
)
LISTED_AT_HARBOUR = (
    b"Holdings of,555-000-1111,As of,2026-03-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency\n"
    b"QZM,Quartz Meadow Fund,10,150.00,1500.00,SGD\n"
    b"QZQ,Quartz Quay Fund,5,120.00,600.00,SGD\n"
    b"QZS,Quartz Shore Fund,3,100.00,300.00,SGD\n"
    b"ON,Quartz Orchard Fund,1,50.00,50.00,SGD\n"
)
LISTED_AT_TERN = (
    b"Assets at,555-000-5555,As of,2026-03-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency\n"
    b"QZS,Quartz Shore Fund,1,100.00,100.00,SGD\n"
)


def judges_purchases(payers: list[dict]) -> list[dict]:
    said = {"SALARY": "SALARY", "BUY": "INVESTMENT_TRADE"}
    return [
        {"index": payer["index"], "category": said[payer["text"].split()[0]], "why": "as printed"} for payer in payers
    ]


@pytest.mark.uc("UC-32", "UC-33")
def test_a_purchase_that_names_a_security_of_one_broker_is_not_held_beside_its_list(
    start, sign_in, work, model, read_files
):
    model.says("Holdings of", EXPORT)
    model.says("Assets at", EXPORT | {"institution": "Tern Brokers"})
    model.says("BUY QZM", BANK_LAYOUT)
    model.judges = judges_purchases
    app = sign_in(start())
    work(**model.settings)
    files = (("bank.csv", UNNAMED_BROKER_BANK), ("harbour.csv", LISTED_AT_HARBOUR), ("tern.csv", LISTED_AT_TERN))
    for name, content in files:
        upload(app, name, content)
    read_files(app)
    booked(app)

    def assets(day: str) -> dict[str, Decimal]:
        sheet = report(app, "balance-sheet", as_of_date=day)
        assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet
        return {of["name"]: Decimal(of["amount"]) for of in sheet["assets"] if Decimal(of["amount"])}

    bank, harbour, tern = "Ferry Bank 9999", "Harbour Brokers 1111 holdings", "Tern Brokers 5555 holdings"
    # What bought QZM and the Quay fund is in Harbour's list. What bought QZS, which two brokers list, and what names
    # no security stay at what was paid.
    assert assets("2026-03-31") == {bank: 8000, harbour: 2450, tern: 100, "Investments": 500}

    drawer = app.post("/accounts", json={"name": "Cash in the drawer", "type": "asset", "currency": "SGD"}).json()
    meadow = {"symbol": "QZM", "currency": "SGD"}
    for said in (
        {"side": "BUY", "day": "2026-03-05", "units": "10", "price": "100"},
        {"side": "SELL", "day": "2026-04-10", "units": "4", "price": "120", "cash_account_id": drawer["id"]},
    ):
        sent = app.post("/trades", json=meadow | said)
        assert sent.status_code == 201, sent.text
    assert assets("2026-04-30") == {
        bank: 8000,
        "Cash in the drawer": 480,
        harbour: 1850,  # 6 of the 10 units of QZM are left
        tern: 100,
        "Investments": 500,
    }
    # The broker's account keeps what was paid for what is left there: 600 of QZM and the 500 of the Quay fund.
    balances = {
        of["name"]: sum(Decimal(each["amount"]) for each in of["balances"])
        for of in app.get("/accounts").json()["items"]
    }
    assert (balances["Harbour Brokers 1111"], balances["Investments"]) == (1100, 500)
