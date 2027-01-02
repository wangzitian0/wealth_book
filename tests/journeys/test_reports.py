"""The reports of an account in another currency: without a rate, with the fetched closes before each day, over an
exchange, and with a close that a person set. The figures are the arithmetic of the exports below."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload

DOLLARS = (
    b"Dollar account of,111-222-333\n"
    b"From,2026-01-01,To,2026-01-31,Opening,1000.00,Closing,980.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-10,INTEREST CREDIT,10.00\n"
    b"2026-01-20,SERVICE CHARGE,-30.00\n"
)
HOME = (
    b"Home account of,444-555-666\n"
    b"From,2026-01-01,To,2026-01-31,Opening,510.00,Closing,500.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-20,SERVICE CHARGE,-10.00\n"
)
# February: money goes from the one to the other, and the bank takes 3 more than the rate of the day makes it.
DOLLARS_IN_FEBRUARY = (
    b"Dollar account of,111-222-333\n"
    b"From,2026-02-01,To,2026-02-28,Opening,980.00,Closing,1080.00\n"
    b"Date,Details,Amount\n"
    b"2026-02-10,TRANSFER FROM OWN ACCOUNT,100.00\n"
)
HOME_IN_FEBRUARY = (
    b"Home account of,444-555-666\n"
    b"From,2026-02-01,To,2026-02-28,Opening,500.00,Closing,347.00\n"
    b"Date,Details,Amount\n"
    b"2026-02-10,TRANSFER TO OWN ACCOUNT,-153.00\n"
)
LAYOUT = {
    "header_line": 2,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "in",
    "account_cell": [0, 1],
    "balances": [
        {"kind": "opening", "cell": [1, 5], "date_cell": [1, 1]},
        {"kind": "closing", "cell": [1, 7], "date_cell": [1, 3]},
    ],
}
SAID = {
    "INTEREST CREDIT": "INTEREST",
    "SERVICE CHARGE": "FEES",
    "TRANSFER FROM OWN ACCOUNT": "TRANSFER",
    "TRANSFER TO OWN ACCOUNT": "TRANSFER",
}
JANUARY = {"start_date": "2026-01-01", "end_date": "2026-01-31"}


def judges(payers: list[dict]) -> list[dict]:
    return [{"index": payer["index"], "category": SAID[payer["text"]], "why": "as printed"} for payer in payers]


def figures(found: dict, *names: str) -> list[Decimal]:
    return [Decimal(found[name]) for name in names]


def lines_of(lines: list[dict], name: str = "name") -> list[tuple]:
    """Each line as its name, currency, amount and amount in its own currency."""
    return sorted((line[name], line["source_currency"], *figures(line, "amount", "native_amount")) for line in lines)


def to_cash(app, **days) -> tuple:
    """The operating profit, the steps from it and the net cash flow that they come to."""
    found = report(app, "cash-flow/bridge", **days)
    steps = {of["key"]: Decimal(of["amount"]) for of in found["steps"]}
    profit, net = figures(found, "operating_profit", "net_cash_flow")
    assert profit + sum(steps.values()) == net, found
    return profit, steps, net


def sheet_of(app) -> dict:
    sheet = report(app, "balance-sheet", as_of_date="2026-01-31")
    assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0
    return sheet


@pytest.mark.uc("UC-30", "UC-42")
def test_the_reports_translate_a_foreign_account_and_say_what_has_no_rate(
    start, sign_in, work, model, read_files, rates
):
    model.judges = judges
    model.says("Dollar account of", LAYOUT | {"currency": "USD"})
    model.says("Home account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload(app, "dollars.csv", DOLLARS)
    upload(app, "home.csv", HOME)
    read_files(app)
    booked(app)

    # The provider knows no rate: the dollars are listed, in no total, and never added to the rest.
    sheet = sheet_of(app)
    assert sorted((line["source_currency"], *figures(line, "amount", "native_amount")) for line in sheet["assets"]) == [
        ("SGD", 500, 500),
        ("USD", 0, 980),
    ]
    assert figures(sheet, "total_assets", "total_equity", "net_income") == [500, 510, -10]
    assert [(of["type"], of["base_currency"], of["quote_currency"]) for of in sheet["fx_warnings"]] == [
        ("missing_fx_rate", "USD", "SGD")
    ]
    income = report(app, "income-statement", **JANUARY)
    assert lines_of(income["income"]) == [("Income - Interest", "USD", 0, 10)]
    # Two lines of one name say their currencies; the one that has its name to itself does not.
    assert lines_of(income["expenses"]) == [
        ("Expense - Fees (SGD)", "SGD", 10, 10),
        ("Expense - Fees (USD)", "USD", 0, 30),
    ]
    assert [of["name"] for of in sheet["equity"]] == ["Opening balances (SGD)", "Opening balances (USD)"]
    assert figures(income, "total_income", "total_expenses") == [0, 10]
    assert income["fx_warnings"] == sheet["fx_warnings"]
    flow = report(app, "cash-flow", **JANUARY)
    assert figures(flow["summary"], "beginning_cash", "ending_cash") == [510, 500]
    # Cash is laid out by the label of what it was for. Two lines of one label say their currencies.
    assert lines_of(flow["lines"], "description") == [
        ("Investing › Interest and dividends", "USD", 0, 10),
        ("Living › Other spending (SGD)", "SGD", -10, -10),
        ("Living › Other spending (USD)", "USD", 0, -30),
    ]
    assert [(of["currency"], *figures(of, "beginning_cash", "ending_cash")) for of in flow["unconverted_cash"]] == [
        ("USD", 1000, 980)
    ]
    assert (flow["proof_state"], flow["proof_reasons"]) == ("unproven", ["missing_fx_rate"])
    assert flow["cash_bridge"]["reconciles"]

    # The provider has closes now and a person asks it again: the next report fetches the rates of the days, and the
    # books follow.
    rates.closes["USDSGD"] = {"2025-12-31": "1.3", "2026-01-09": "1.4", "2026-01-19": "1.5", "2026-01-29": "1.6"}
    assert app.post("/prices/fetch").status_code == 200
    sheet = sheet_of(app)
    assert sheet["fx_warnings"] == []
    # Held at the close before the day; booked and earned at the close before the day of each movement.
    names = ("total_assets", "total_equity", "net_income", "unrealized_fx_gain_loss", "cta_adjustment")
    assert figures(sheet, *names) == [2068, 1810, -41, 299, 0]
    income = report(app, "income-statement", **JANUARY)
    assert figures(income, "total_income", "total_expenses", "net_income") == [14, 55, -41]
    flow = report(app, "cash-flow", **JANUARY)
    assert figures(flow["summary"], "beginning_cash", "ending_cash") == [1810, 2068]
    assert figures(flow["cash_bridge"], "classified_activity", "fx_effect", "discrepancy") == [-41, 299, 0]
    assert (flow["proof_state"], flow["fx_warnings"], flow["unconverted_cash"]) == ("proven", [], [])

    # An exchange is no income and no spending: what its two sides differ by is part of the exchange gain.
    rates.closes["USDSGD"]["2026-02-09"] = "1.5"
    upload(app, "dollars-february.csv", DOLLARS_IN_FEBRUARY)
    upload(app, "home-february.csv", HOME_IN_FEBRUARY)
    read_files(app)
    booked(app)
    february = {"start_date": "2026-02-01", "end_date": "2026-02-28"}
    listed = app.get("/transactions", params={"start": "2026-02-01", "end": "2026-02-28"}).json()["items"]
    assert [of["transfer"] for of in listed] == [True]  # an exchange, whatever its rate leaves over
    income = report(app, "income-statement", **february)
    assert lines_of(income["income"]) == []
    assert lines_of(income["expenses"]) == []
    assert lines_of(income["exchange_lines"]) == [("Expense - Exchange Differences", "SGD", 3, 3)]
    flow = report(app, "cash-flow", **february)
    assert flow["lines"] == flow["by_label"] == []
    # From 2068 to 1967: the dollars held lost 98 to the rate, and the exchange 3.
    assert figures(flow["summary"], "beginning_cash", "ending_cash") == [2068, 1967]
    assert figures(flow["cash_bridge"], "fx_effect", "discrepancy") == [-101, 0]
    assert figures(income, "net_income", "exchange_gain", "net_profit") == [0, -101, -101]

    # A close that a person sets takes the place of the fetched one of its day: the one that prices Jan 31.
    stated = {"currency": "USD", "day": "2026-01-29", "rate": "2"}
    assert app.put("/exchange-rates", json=stated).status_code == 204
    sheet = sheet_of(app)
    assert figures(sheet, *names) == [2460, 1810, -41, 691, 0]


@pytest.mark.uc("UC-42")
def test_what_rounding_leaves_of_an_exchange_has_no_line(start, sign_in, work, model, read_files, rates):
    a_model_of_both_accounts(model)
    rates.closes["USDSGD"] = "1.530001"  # the 100 dollars that arrive make 153.0001 of the 153.00 that left
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload(app, "dollars-february.csv", DOLLARS_IN_FEBRUARY)
    upload(app, "home-february.csv", HOME_IN_FEBRUARY)
    read_files(app)
    booked(app)
    february = {"start_date": "2026-02-01", "end_date": "2026-02-28"}
    income = report(app, "income-statement", **february)
    # It would read 0.00. The exchange gain still has it, and the sheet adds up.
    assert (income["income"], income["expenses"], income["exchange_lines"]) == ([], [], [])
    assert figures(income, "total_income", "total_expenses", "exchange_gain") == [0, 0, Decimal("0.0001")]
    assert report(app, "balance-sheet", as_of_date="2026-02-28")["is_balanced"]


def a_model_of_both_accounts(model) -> None:
    model.judges = judges
    model.says("Dollar account of", LAYOUT | {"currency": "USD"})
    model.says("Home account of", LAYOUT | {"currency": "SGD"})


@pytest.mark.uc("UC-02")
def test_the_reports_add_up_in_the_base_currency_that_the_user_chooses(start, sign_in, work, model, read_files, rates):
    a_model_of_both_accounts(model)
    rates.closes |= {"USDSGD": "1.25", "SGDUSD": "0.8"}
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload(app, "dollars.csv", DOLLARS)
    upload(app, "home.csv", HOME)
    read_files(app)
    booked(app)

    def read() -> tuple[dict, dict, dict]:
        flow = report(app, "cash-flow", **JANUARY)
        assert flow["cash_bridge"]["reconciles"] and flow["proof_state"] == "proven"
        return sheet_of(app), report(app, "income-statement", **JANUARY), flow

    sheet, income, flow = read()
    assert (sheet["currency"], *figures(sheet, "total_assets", "total_equity", "net_income")) == (
        "SGD",
        1725,
        1760,
        -35,
    )

    assert app.patch("/settings", json={"base_currency": "USD"}).status_code == 200
    sheet, income, flow = read()
    assert {of["currency"] for of in (sheet, income, flow)} == {"USD"}
    assert lines_of(sheet["assets"]) == [("2333", "USD", 980, 980), ("5666", "SGD", 400, 500)]
    assert figures(sheet, "total_assets", "total_equity", "net_income") == [1380, 1408, -28]
    assert lines_of(income["income"]) == [("Income - Interest", "USD", 10, 10)]
    assert lines_of(income["expenses"]) == [
        ("Expense - Fees (SGD)", "SGD", 8, 10),
        ("Expense - Fees (USD)", "USD", 30, 30),
    ]
    assert figures(income, "total_income", "total_expenses", "net_income") == [10, 38, -28]
    assert figures(flow["summary"], "beginning_cash", "ending_cash") == [1408, 1380]
    assert figures(flow["cash_bridge"], "classified_activity") == [-28]
    assert {entry["base_currency"] for entry in app.get("/journal-entries").json()["items"]} == {"USD"}

    assert app.patch("/settings", json={"base_currency": "SGD"}).status_code == 200
    sheet, *_ = read()
    assert (sheet["currency"], *figures(sheet, "total_assets", "total_equity", "net_income")) == (
        "SGD",
        1725,
        1760,
        -35,
    )


@pytest.mark.uc("UC-02")
def test_a_stated_rate_serves_the_other_way_round_after_the_base_currency_changes(
    start, sign_in, work, model, read_files, rates
):
    a_model_of_both_accounts(model)
    app = sign_in(start(**rates.settings))  # the provider knows no rate
    work(**model.settings, **rates.settings)
    upload(app, "dollars.csv", DOLLARS)
    upload(app, "home.csv", HOME)
    read_files(app)
    booked(app)
    stated = {"currency": "USD", "day": "2025-12-31", "rate": "1.25"}  # in Singapore dollars, the base then
    assert app.put("/exchange-rates", json=stated).status_code == 204
    assert figures(sheet_of(app), "total_assets", "total_equity", "net_income") == [1725, 1760, -35]

    # One Singapore dollar is 0.8 of a dollar: nothing more has to be said.
    assert app.patch("/settings", json={"base_currency": "USD"}).status_code == 200
    sheet = sheet_of(app)
    assert figures(sheet, "total_assets", "total_equity", "net_income") == [1380, 1408, -28]
    assert lines_of(sheet["assets"]) == [("2333", "USD", 980, 980), ("5666", "SGD", 400, 500)]


@pytest.mark.uc("UC-30")
@pytest.mark.parametrize(
    "direct",
    [None, {"2026-01-30": "1.6"}],  # no history at all, or only a recent day of it
    ids=["no-direct-pair", "one-recent-day"],
)
def test_a_pair_with_no_history_is_asked_the_other_way_round(start, sign_in, work, model, read_files, rates, direct):
    a_model_of_both_accounts(model)
    rates.closes["SGDUSD"] = "0.8"  # one US dollar is then 1.25 Singapore dollars
    if direct is not None:
        rates.closes["USDSGD"] = direct
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload(app, "dollars.csv", DOLLARS)
    upload(app, "home.csv", HOME)
    read_files(app)
    booked(app)

    sheet = sheet_of(app)
    # The day of the report takes the pair's own close where it has one: 980 dollars at 1.6, else at 1.25.
    held = Decimal("1568") if direct else Decimal("1225")
    assert lines_of(sheet["assets"]) == [("2333", "USD", held, 980), ("5666", "SGD", 500, 500)]
    assert sheet["fx_warnings"] == []
    income = report(app, "income-statement", **JANUARY)
    assert figures(income, "total_income", "total_expenses") == [Decimal("12.5"), Decimal("47.5")]


@pytest.mark.parametrize("page", [None, b"<html>Too many requests</html>"], ids=["has-no-close", "gives-no-answer"])
def test_what_the_rate_provider_left_unanswered_is_not_asked_by_every_report(
    start, sign_in, work, model, read_files, rates, page
):
    a_model_of_both_accounts(model)
    rates.page = page
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload(app, "dollars.csv", DOLLARS)
    upload(app, "home.csv", HOME)
    read_files(app)
    booked(app)
    sheet_of(app)

    asked = len(rates.asked)
    assert [of["type"] for of in sheet_of(app)["fx_warnings"]] == ["missing_fx_rate"]
    report(app, "income-statement", **JANUARY)
    assert len(rates.asked) == asked

    rates.page = None
    rates.closes["USDSGD"] = "1.5"
    assert app.post("/prices/fetch").status_code == 200  # a person asks for the market's newest
    assert sheet_of(app)["fx_warnings"] == []


# Exports that print the balance beside each row and nothing above the table. One lists the oldest row first, one the
# newest first, and a card prints what is owed.
OLDEST_FIRST = (
    b"Account No:,120-9-467781\n"
    b"Date,Details,Debit,Credit,Balance\n"
    b"02 Nov 2026,RENT,1000.00,,9000.00\n"
    b"05 Nov 2026,SALARY,,500.00,9500.00\n"
    b"20 Nov 2026,GROCER,200.00,,9300.00\n"
)
NEWEST_FIRST = (
    b"Wallet No:,330-1-225512\n"
    b"Date,Details,Debit,Credit,Balance\n"
    b"10 Nov 2026,CASHBACK,,50.00,1950.00\n"
    b"03 Nov 2026,BOOKSHOP,100.00,,1900.00\n"
)
OWED_ON_A_CARD = (
    b"Card No:,4000-0000-0000-3304\n"
    b"Date,Details,Charge,Payment,Balance\n"
    b"04 Nov 2026,CINEMA,100.00,,600.00\n"
    b"12 Nov 2026,THANK YOU,,200.00,400.00\n"
)


def test_an_export_with_only_running_balances_gives_the_balances_of_both_ends(start, sign_in, work, model, read_files):
    layout = {"header_line": 1, "date": 0, "date_format": "%d %b %Y", "description": [1], "debit": 2, "credit": 3,
              "balance": 4, "currency": "SGD", "account_cell": [0, 1]}  # fmt: skip
    model.says("GROCER", {**layout, "institution": "Sample Bank"})
    model.says("BOOKSHOP", {**layout, "institution": "Sample Wallet"})
    model.says("CINEMA", {**layout, "institution": "Sample Card", "card": True})
    model.judges = lambda payers: [{"index": of["index"], "category": "TO_CONFIRM", "why": "new"} for of in payers]
    app = sign_in(start())
    for name, content in (("bank.csv", OLDEST_FIRST), ("wallet.csv", NEWEST_FIRST), ("card.csv", OWED_ON_A_CARD)):
        upload(app, name, content)
    work(**model.settings)
    read_files(app)
    booked(app)

    sheet = report(app, "balance-sheet", as_of_date="2026-11-30")
    held = {line["name"]: Decimal(line["amount"]) for line in sheet["assets"] + sheet["liabilities"]}
    assert held == {
        "Sample Bank 7781": Decimal("9300"),
        "Sample Wallet 5512": Decimal("1950"),
        "Sample Card 3304": Decimal("400"),
    }
    # What was there before the first rows: 10,000 and 2,000 held, 500 owed.
    assert Decimal(sheet["total_equity"]) == Decimal("11500")
    assert sheet["is_balanced"]


def _export(tag: str, number: str, month: int, opening: str, closing: str, moved: str) -> bytes:
    return (
        f"Account of,{number}\n"
        f"From,2026-{month:02}-01,To,2026-{month:02}-28,Opening,{opening},Closing,{closing}\n"
        "Date,Details,Amount\n"
        f"2026-{month:02}-10,{tag},{moved}\n"
    ).encode()


def test_two_spellings_of_one_bank_are_one_account_and_two_banks_stay_apart(start, sign_in, work, model, read_files):
    # What the model reads as the name on each export, and a payee that only that export names. The number is masked
    # before the model sees it, so the payee is what tells the prompts apart.
    files = {
        # One month after the other, the legal form written differently.
        "PAYEE ONE": ("Acme Bank Ltd", "111-000-001", 1, "10000.00", "9000.00", "-1000.00"),
        "PAYEE TWO": ("Acme Bank Ltd.", "222-000-001", 2, "9000.00", "8500.00", "-500.00"),
        # A month between them, so that the balances cannot say that they are of one account.
        "PAYEE THREE": ("Birch Bank", "111-000-002", 1, "700.00", "600.00", "-100.00"),
        "PAYEE FOUR": ("Birch Bank Limited", "222-000-002", 3, "550.00", "500.00", "-50.00"),
        # Short and long name. One ends where the other starts.
        "PAYEE FIVE": ("CDB", "111-000-003", 1, "300.00", "200.00", "-100.00"),
        "PAYEE SIX": ("Cedar Development Bank", "222-000-003", 2, "200.00", "150.00", "-50.00"),
        # Two banks, the same last four digits, and nothing that joins them.
        "PAYEE SEVEN": ("Dune Bank", "111-000-004", 1, "40.00", "30.00", "-10.00"),
        "PAYEE EIGHT": ("Elm Bank", "222-000-004", 1, "90.00", "70.00", "-20.00"),
    }
    for payee, (institution, *_) in files.items():
        model.says(payee, {**LAYOUT, "currency": "SGD", "institution": institution})
    model.judges = lambda payers: [{"index": of["index"], "category": "FEES", "why": "as printed"} for of in payers]
    app = sign_in(start())
    for place, (payee, (_, *export)) in enumerate(files.items()):
        upload(app, f"{place}.csv", _export(payee, *export))
    work(**model.settings)
    read_files(app)
    booked(app)

    sheet = report(app, "balance-sheet", as_of_date="2026-03-31")
    held = sorted((line["name"].rsplit(" ", 1)[1], Decimal(line["amount"])) for line in sheet["assets"])
    assert held == [
        ("0001", Decimal("8500")),
        ("0002", Decimal("500")),
        ("0003", Decimal("150")),
        ("0004", Decimal("30")),
        ("0004", Decimal("70")),
    ]


@pytest.mark.parametrize("answer", [b"<html>Too many requests</html>", b"[]", b'{"chart": {"result": [null]}}'])
def test_a_rate_provider_that_answers_something_else_leaves_the_books(
    start, sign_in, work, model, read_files, rates, answer
):
    rates.page = answer
    model.judges = judges
    model.says("Dollar account of", LAYOUT | {"currency": "USD"})
    model.says("Home account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload(app, "dollars.csv", DOLLARS)
    upload(app, "home.csv", HOME)
    read_files(app)
    booked(app)

    assert rates.asked  # the provider was asked, and answered
    sheet = sheet_of(app)
    assert figures(sheet, "total_assets", "total_equity", "net_income") == [500, 510, -10]
    assert [of["type"] for of in sheet["fx_warnings"]] == ["missing_fx_rate"]


# A year's first month with everything that moves cash: pay and rent, a loan taken out and paid back with its interest,
# fund units bought, their dividend, and a part of them sold again.
MONEY_BOOK = (
    b"Money account of,777-888-999\n"
    b"From,2026-01-01,To,2026-01-31,Opening,10000.00,Closing,27543.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-05,SALARY ACME,5000.00\n"
    b"2026-01-06,LOAN DRAWDOWN CEDAR LENDING,20000.00\n"
    b"2026-01-08,BUY UNITS QZFUND,-8000.00\n"
    b"2026-01-10,RENT,-1500.00\n"
    b"2026-01-15,QZFUND DIVIDEND,120.00\n"
    b"2026-01-20,LOAN REPAYMENT CEDAR LENDING,-1000.00\n"
    b"2026-01-20,LOAN INTEREST CEDAR LENDING,-80.00\n"
    b"2026-01-25,INTEREST CREDIT,3.00\n"
    b"2026-01-28,SELL UNITS QZFUND,3000.00\n"
)
MONEY_SAID = {
    "SALARY ACME": "SALARY",
    "LOAN DRAWDOWN CEDAR LENDING": "LOAN_PRINCIPAL",
    "BUY UNITS QZFUND": "INVESTMENT_TRADE",
    "RENT": "HOUSING",
    "QZFUND DIVIDEND": "INVESTMENT_INCOME",
    "LOAN REPAYMENT CEDAR LENDING": "LOAN_PRINCIPAL",
    "LOAN INTEREST CEDAR LENDING": "INTEREST_EXPENSE",
    "INTEREST CREDIT": "INTEREST",
    "SELL UNITS QZFUND": "INVESTMENT_TRADE",
}


def flows(flow: dict) -> list[tuple]:
    """The lines of a cash flow statement as their label and amount."""
    return sorted((of["description"], Decimal(of["amount"])) for of in flow["lines"])


@pytest.mark.uc("UC-42", "UC-45")
def test_the_cash_flow_lays_every_movement_out_by_label_and_reconciles(start, sign_in, work, model, read_files):
    model.judges = lambda payers: [
        {"index": of["index"], "category": MONEY_SAID[of["text"]], "why": "as printed"} for of in payers
    ]
    model.says("Money account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start())
    work(**model.settings)
    upload(app, "money.csv", MONEY_BOOK)
    read_files(app)
    booked(app)

    flow = report(app, "cash-flow", **JANUARY)
    assert flows(flow) == [
        ("Borrowing and repayment › Loan interest", -80),
        ("Borrowing and repayment › Loan principal", -1000),
        ("Borrowing and repayment › Loan principal", 20000),
        ("Investing › Interest and dividends", 123),  # the interest and the dividend
        ("Investing › Investment trades", -8000),
        ("Investing › Investment trades", 3000),
        ("Living › Home", -1500),
        ("Work income › Salary", 5000),
    ]
    # A label comes to what is under it: what came in less what went out.
    top = {of["name"]: Decimal(of["total"]) for of in flow["by_label"] if of["parent_id"] is None}
    assert top == {"Work income": 5000, "Living": -1500, "Investing": -4877, "Borrowing and repayment": 18920}
    assert figures(flow["summary"], "net_cash_flow") == [17543]
    assert figures(flow["summary"], "beginning_cash", "ending_cash") == [10000, 27543]
    bridge = flow["cash_bridge"]
    assert figures(bridge, "classified_activity", "cash_delta", "fx_effect", "discrepancy") == [17543, 17543, 0, 0]
    assert (bridge["reconciles"], flow["proof_state"]) == (True, "proven")
    # From profit to cash: the loan and the units are what is between them.
    assert to_cash(app, **JANUARY) == (3543, {"fund_trades": -5000, "loan_principal": 19000}, 17543)

    # Every category stands under one upper node of the accounting standard.
    statement = report(app, "income-statement", **JANUARY)
    above = {of["key"]: of["parent"] for of in statement["nodes"]}
    assert {(of["category"], above[of["node"]]) for side in ("income", "expenses") for of in statement[side]} == {
        ("SALARY", "income.revenue"),
        ("INTEREST", "income.investment"),
        ("INVESTMENT_INCOME", "income.investment"),
        ("HOUSING", "expense.operating"),
        ("INTEREST_EXPENSE", "expense.finance"),
    }

    # A loan and the units are no income and no spending: they stand on the balance sheet.
    income = report(app, "income-statement", **JANUARY)
    assert figures(income, "total_income", "total_expenses") == [5123, 1580]
    sheet = sheet_of(app)
    assert {of["name"]: Decimal(of["amount"]) for of in sheet["assets"] + sheet["liabilities"]} == {
        "8999": 27543,  # the export names no institution: the account is its number
        "Investments": 5000,
        "Loans Payable": 19000,
    }


# A month on a card that the bank pays: a pair of shoes goes back to the shop, a grocer gives a credit that the model
# calls a refund, and an airline gives back a fare that no file here shows. The bank pays the card the same amount as
# the shoes' refund, on the same day.
CARD_MONTH = (
    b"Card account of,4000-0000-0000-1207\n"
    b"From,2026-01-01,To,2026-01-31,Opening,0.00,Closing,-85.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-05,STRIDEWELL SHOES,-210.00\n"
    b"2026-01-08,GREENLEAF MARKET,-40.00\n"
    b"2026-01-09,GREENLEAF CREDIT NOTE,10.00\n"
    b"2026-01-12,SKYWAYS FARE REFUND,25.00\n"
    b"2026-01-26,STRIDEWELL SHOES REFUND,65.00\n"
    b"2026-01-26,PAYMENT RECEIVED - THANK YOU,65.00\n"
)
PAYING_BANK = (
    b"Paying account of,222-333-444\n"
    b"From,2026-01-01,To,2026-01-31,Opening,1000.00,Closing,935.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-26,STRIDEWELL CARD PAYMENT,-65.00\n"
)
CARD_SAID = {
    "STRIDEWELL SHOES": "SHOPPING",
    "STRIDEWELL SHOES REFUND": "SHOPPING",
    "GREENLEAF MARKET": "GROCERIES",
    "GREENLEAF CREDIT NOTE": "REFUND",
    "SKYWAYS FARE REFUND": "TRAVEL",
    "PAYMENT RECEIVED - THANK YOU": "CARD_REPAYMENT",
    "STRIDEWELL CARD PAYMENT": "CARD_REPAYMENT",
}


@pytest.mark.uc("UC-29")
def test_money_back_beyond_what_was_spent_on_it_is_income(start, sign_in, work, model, read_files):
    said = {"SKYWAYS FARE": "TRAVEL", "SKYWAYS FARE REFUND": "TRAVEL"}
    model.judges = lambda payers: [
        {"index": of["index"], "category": said[of["text"]], "why": "as printed"} for of in payers
    ]
    model.says("Paying account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start())
    work(**model.settings)
    upload(app, "bank.csv",
           b"Paying account of,222-333-444\n"
           b"From,2026-01-01,To,2026-01-31,Opening,1000.00,Closing,1400.00\n"
           b"Date,Details,Amount\n"
           b"2026-01-05,SKYWAYS FARE,-100.00\n"
           b"2026-01-20,SKYWAYS FARE REFUND,500.00\n")  # fmt: skip
    read_files(app)
    booked(app)

    income = report(app, "income-statement", **JANUARY)
    assert lines_of(income["income"]) == [("Income - Refunds", "SGD", 500, 500)]
    assert lines_of(income["expenses"]) == [("Expense - Travel", "SGD", 100, 100)]


@pytest.mark.uc("UC-29", "UC-42")
def test_a_card_refund_lowers_the_spending_and_its_payment_clears_the_card(start, sign_in, work, model, read_files):
    model.judges = lambda payers: [
        {"index": of["index"], "category": CARD_SAID[of["text"]], "why": "as printed"} for of in payers
    ]
    model.says("Card account of", LAYOUT | {"currency": "SGD", "card": True})
    model.says("Paying account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start())
    work(**model.settings)
    upload(app, "card.csv", CARD_MONTH)
    upload(app, "bank.csv", PAYING_BANK)
    read_files(app)
    booked(app)

    def spent() -> tuple[list[tuple], list[tuple]]:
        income = report(app, "income-statement", **JANUARY)
        return lines_of(income["income"]), lines_of(income["expenses"])

    # The shoes cost what did not come back. What the model calls a refund alone is income, and so is a fare that comes
    # back where nothing was spent on travel.
    assert spent() == (
        [("Income - Refunds", "SGD", 35, 35)],
        [("Expense - Groceries", "SGD", 40, 40), ("Expense - Shopping", "SGD", 145, 145)],
    )
    # A person says that the credit was for groceries: it is no income then.
    refund = next(of for of in app.get("/payers").json()["items"] if of["name"] == "GREENLEAF CREDIT NOTE")
    word = {"row_id": refund["row_id"], "category": "GROCERIES"}
    assert app.put("/judgements", json={"items": [word]}).status_code == 204
    assert spent() == (
        [("Income - Refunds", "SGD", 25, 25)],
        [("Expense - Groceries", "SGD", 30, 30), ("Expense - Shopping", "SGD", 145, 145)],
    )

    # The payment left the bank and reached the card: neither spending nor money on its way, and the refund of the
    # same amount is not taken for it.
    sheet = sheet_of(app)
    assert {of["name"]: Decimal(of["amount"]) for of in sheet["assets"] + sheet["liabilities"]} == {
        "3444": 935,
        "1207": 85,
    }
    assert figures(sheet, "total_assets", "total_liabilities", "net_income") == [935, 85, -150]
    flow = report(app, "cash-flow", **JANUARY)
    # What the payment paid: the oldest debt first, so it is all of the shoes.
    assert flows(flow) == [("Living › Shopping", -65)]
    assert figures(flow["summary"], "beginning_cash", "ending_cash") == [1000, 935]
    assert flow["cash_bridge"]["reconciles"]


# Money goes into dollars in January and all of it comes back in February, at a better rate.
HOME_TO_DOLLARS = (
    b"Home account of,444-555-666\n"
    b"From,2026-01-01,To,2026-01-31,Opening,500.00,Closing,350.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-10,TRANSFER TO OWN ACCOUNT,-150.00\n"
)
DOLLARS_IN = (
    b"Dollar account of,111-222-333\n"
    b"From,2026-01-01,To,2026-01-31,Opening,0.00,Closing,100.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-10,TRANSFER FROM OWN ACCOUNT,100.00\n"
)
DOLLARS_OUT = (
    b"Dollar account of,111-222-333\n"
    b"From,2026-02-01,To,2026-02-28,Opening,100.00,Closing,0.00\n"
    b"Date,Details,Amount\n"
    b"2026-02-10,TRANSFER TO OWN ACCOUNT,-100.00\n"
)
HOME_FROM_DOLLARS = (
    b"Home account of,444-555-666\n"
    b"From,2026-02-01,To,2026-02-28,Opening,350.00,Closing,510.00\n"
    b"Date,Details,Amount\n"
    b"2026-02-10,TRANSFER FROM OWN ACCOUNT,160.00\n"
)


@pytest.mark.uc("UC-30")
def test_a_gain_on_money_that_was_changed_back_is_no_longer_unrealized(start, sign_in, work, model, read_files):
    model.judges = judges
    model.says("Dollar account of", LAYOUT | {"currency": "USD"})
    model.says("Home account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start())
    work(**model.settings)
    for day, rate in (("2026-01-09", "1.5"), ("2026-01-29", "1.55"), ("2026-02-09", "1.6")):
        assert app.put("/exchange-rates", json={"currency": "USD", "day": day, "rate": rate}).status_code == 204
    for name, content in (("home.csv", HOME_TO_DOLLARS), ("dollars.csv", DOLLARS_IN)):
        upload(app, name, content)
    read_files(app)
    booked(app)
    names = ("total_assets", "total_equity", "net_income", "unrealized_fx_gain_loss", "cta_adjustment")
    # The dollars are still held: what the rate did to them since they were bought is not realized.
    assert figures(sheet_of(app), *names) == [505, 500, 0, 5, 0]

    for name, content in (("home-february.csv", HOME_FROM_DOLLARS), ("dollars-february.csv", DOLLARS_OUT)):
        upload(app, name, content)
    read_files(app)
    booked(app)
    sheet = report(app, "balance-sheet", as_of_date="2026-02-28")
    assert sheet["is_balanced"]
    # Nothing is held in dollars: the 10 that was made is no longer on the line of what is unrealized.
    assert figures(sheet, *names) == [510, 500, 0, 0, 10]


CHARGED_IN_FEBRUARY = (
    b"Home account of,444-555-666\n"
    b"From,2026-02-01,To,2026-02-28,Opening,500.00,Closing,347.00\n"
    b"Date,Details,Amount\n"
    b"2026-02-10,SERVICE CHARGE,-153.00\n"
)


@pytest.mark.uc("UC-40")
def test_net_worth_over_a_period_is_the_balance_sheet_of_each_of_its_days_or_months(
    start, sign_in, work, model, read_files
):
    model.judges = judges
    model.says("Home account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start())
    assert report(app, "net-worth", start_date="2026-01-01", end_date="2026-02-28")["points"] == []
    work(**model.settings)
    upload(app, "january.csv", HOME)
    upload(app, "february.csv", CHARGED_IN_FEBRUARY)
    read_files(app)
    booked(app)

    def points(start_date: str, end_date: str) -> dict[str, Decimal]:
        found = report(app, "net-worth", start_date=start_date, end_date=end_date)["points"]
        return {of["as_of_date"]: Decimal(of["net_assets"]) for of in found}

    # A short period: a point for each day, from the day the books begin.
    daily = points("2025-12-01", "2026-02-15")
    assert min(daily) == "2026-01-01" and max(daily) == "2026-02-15" and len(daily) == 46
    assert [daily[of] for of in ("2026-01-19", "2026-01-20", "2026-02-09", "2026-02-10")] == [510, 500, 500, 347]
    # A longer one: a point at the end of each month, and at the end of the period where its month still runs.
    assert points("2025-01-01", "2026-03-15") == {"2026-01-31": 500, "2026-02-28": 347, "2026-03-15": 347}
    found = report(app, "net-worth", start_date="2025-01-01", end_date="2026-02-28")["points"]
    for point in found:
        sheet = report(app, "balance-sheet", as_of_date=point["as_of_date"])
        assert {name: point[name] for name in point if name != "as_of_date"} == {
            name: sheet[name] for name in point if name != "as_of_date"
        }


@pytest.mark.uc("UC-40")
def test_the_buckets_of_a_period_add_up_to_its_statements(start, sign_in, work, model, read_files):
    model.judges = judges
    model.says("Home account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start())
    work(**model.settings)
    upload(app, "january.csv", HOME)
    upload(app, "february.csv", CHARGED_IN_FEBRUARY)
    read_files(app)
    booked(app)
    days = {"start_date": "2026-01-01", "end_date": "2026-02-28"}
    income, flow = report(app, "income-statement", **days), report(app, "cash-flow", **days)

    for by, count in (("day", 59), ("week", 9), ("month", 2)):
        found = report(app, "series", by=by, **days)
        points = found["points"]
        assert len(points) == count, by
        assert (points[0]["start_date"], points[-1]["end_date"]) == ("2026-01-01", "2026-02-28")
        assert sum(Decimal(of["net_income"]) for of in points) == Decimal(income["net_income"]), by
        assert sum(Decimal(of["income"]) - Decimal(of["expenses"]) for of in points) == Decimal(income["net_income"]), (
            by
        )
        assert sum(Decimal(of["net_cash"]) for of in points) == Decimal(found["totals"]["net_cash"]), by
        assert Decimal(found["totals"]["net_cash"]) == Decimal(flow["summary"]["net_cash_flow"]), by
        worth = report(app, "net-worth", by=by, **days)["points"]
        assert [of["as_of_date"] for of in worth] == [of["end_date"] for of in points], by

    # The charge of February stands in its day, its week from Monday and its month.
    for by, first in (("day", "2026-02-10"), ("week", "2026-02-09"), ("month", "2026-02-01")):
        (charged,) = [of for of in report(app, "series", by=by, **days)["points"] if of["start_date"] == first]
        assert (Decimal(charged["expenses"]), Decimal(charged["money_out"])) == (153, 153), by
