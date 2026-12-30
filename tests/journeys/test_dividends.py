"""A bank lists a dividend as what arrived. A person says what was withheld, and income is the gross dividend while the
cash stays what it was. Every name and figure is invented."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_journal import account, bank_account, type_entry
from test_reports import LAYOUT

EXPORT = (
    b"Dollar account of,111-222-333\n"
    b"From,2026-01-01,To,2026-01-31,Opening,1000.00,Closing,1070.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-20,DIVIDEND QZX FUND,70.00\n"
)
PERIOD = {"start_date": "2026-01-01", "end_date": "2026-01-31"}


def amounts(lines: list[dict]) -> list[tuple]:
    return sorted((of["name"], Decimal(of["amount"]), Decimal(of["native_amount"])) for of in lines)


def figures(found: dict, *names: str) -> list[Decimal]:
    return [Decimal(found[name]) for name in names]


def a_model(model) -> None:
    model.judges = lambda payers: [{"index": of["index"], "category": "INVESTMENT_INCOME", "why": "x"} for of in payers]
    model.says("Dollar account of", LAYOUT | {"currency": "USD"})


def listed(app) -> list[tuple]:
    """Each dividend as its net, tax, gross and whether a file lists it."""
    return [
        (*figures(of, "net", "tax", "gross"), of["memo"] is not None) for of in app.get("/dividends").json()["items"]
    ]


@pytest.mark.uc("UC-34")
def test_a_dividend_is_split_into_the_gross_and_the_tax_withheld(start, sign_in, work, model, read_files):
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2026-01-01", "rate": "2"}).status_code == 204
    # Said before the statement is there: it waits for the payment.
    said = {"day": "2026-01-20", "currency": "USD", "net": "70", "tax": "30", "security": "QZX"}
    assert app.put("/dividends", json=said).status_code == 204
    assert listed(app) == [(70, 30, 100, False)]
    upload(app, "dollars.csv", EXPORT)
    read_files(app)
    booked(app)

    assert listed(app) == [(70, 30, 100, True)]
    income = report(app, "income-statement", **PERIOD)
    assert amounts(income["income"]) == [("Income - Investment", 200, 100)]
    assert amounts(income["expenses"]) == [("Expense - Dividend Withholding Tax", 60, 30)]
    assert figures(income, "total_income", "total_expenses", "net_income") == [200, 60, 140]
    # What arrived is what arrived: the balance sheet and the cash are as without the split.
    sheet = report(app, "balance-sheet", as_of_date=PERIOD["end_date"])
    assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0
    assert figures(sheet, "total_assets", "net_income") == [2140, 140]
    flow = report(app, "cash-flow", **PERIOD)
    assert figures(flow["summary"], "net_cash_flow", "ending_cash") == [140, 2140]
    assert flow["cash_bridge"]["reconciles"]

    # The tax leads to the row and the file that the dividend is from.
    tax = income["expenses"][0]
    query = {**PERIOD, "account_id": tax["account_id"], "currency": "USD"}
    behind = app.get("/reports/income-statement/entries", params=query).json()
    assert [(of["memo"], Decimal(of["amount"])) for of in behind["items"]] == [("Tax withheld from QZX", 30)]
    assert [of["file_name"] for of in behind["items"][0]["sources"]] == ["dollars.csv"]

    # Said again it is corrected, and taken back the dividend is one net row again.
    assert app.put("/dividends", json=said | {"tax": "10"}).status_code == 204
    assert figures(report(app, "income-statement", **PERIOD), "total_income", "total_expenses") == [160, 20]
    record = app.get("/dividends").json()["items"][0]["id"]
    assert app.delete(f"/dividends/{record}").status_code == 204
    after = report(app, "income-statement", **PERIOD)
    assert amounts(after["income"]) == [("Income - Investment", 140, 70)] and after["expenses"] == []
    assert listed(app) == [(70, 0, 70, True)]

    # Said without the security and then again with it, it is one word of one payment, and the second counts.
    assert app.put("/dividends", json=said | {"security": "", "tax": "20"}).status_code == 204
    assert app.put("/dividends", json=said | {"tax": "30"}).status_code == 204
    assert listed(app) == [(70, 30, 100, True)]
    assert [of["security"] for of in app.get("/dividends").json()["items"]] == ["QZX"]
    assert figures(report(app, "income-statement", **PERIOD), "total_income", "total_expenses") == [200, 60]
    for wrong in ({"tax": "0"}, {"net": "-70"}, {"currency": "XYZ"}):
        assert app.put("/dividends", json=said | wrong).status_code == 422, wrong


@pytest.mark.uc("UC-34")
def test_a_dividend_that_is_typed_as_a_split_and_listed_by_the_bank_counts_once(
    start, sign_in, work, model, read_files
):
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2026-01-01", "rate": "2"}).status_code == 204
    upload(app, "dollars.csv", EXPORT)
    read_files(app)
    booked(app)
    said = {"day": "2026-01-20", "currency": "USD", "net": "70", "tax": "30", "security": "QZX"}
    assert app.put("/dividends", json=said).status_code == 204
    tax = app.post("/accounts", json={"name": "Tax at source", "type": "expense", "currency": "USD"}).json()["id"]
    cash, income = bank_account(app)["id"], account(app, "Income - Investment")["id"]
    typed = type_entry(
        app, "2026-01-20", "Dividend advice", (cash, "debit", "70"), (tax, "debit", "30"), (income, "credit", "100")
    )
    assert typed.status_code == 201, typed.text

    # The typed entry stands for the row and says the tax itself: what was said of the net payment adds nothing to it.
    income_statement = report(app, "income-statement", **PERIOD)
    assert figures(income_statement, "total_income", "total_expenses", "net_income") == [200, 60, 140]
    assert figures(report(app, "balance-sheet", as_of_date=PERIOD["end_date"]), "total_assets") == [2140]
    # That word now finds no payment of its own, and is listed as such.
    assert listed(app) == [(100, 0, 100, True), (70, 30, 100, False)]


@pytest.mark.uc("UC-34")
def test_a_dividend_that_no_file_lists_is_recorded_with_its_gross_and_the_tax(start, sign_in, work, model, read_files):
    a_model(model)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2026-01-01", "rate": "2"}).status_code == 204
    account_of = {"name": "Broker cash", "type": "asset", "currency": "USD", "kind": "bank"}
    cash = app.post("/accounts", json=account_of).json()["id"]
    said = {"day": "2026-01-19", "currency": "USD", "gross": "100", "tax": "30", "security": "QZX", "account_id": cash}
    for wrong in ({"tax": "100"}, {"gross": "0"}, {"security": " "}, {"currency": "SGD"}):
        assert app.post("/dividends", json=said | wrong).status_code == 422, wrong
    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.post("/dividends", json=said).status_code == 404

    # Recorded twice it is one payment.
    assert app.post("/dividends", json=said).status_code == 204
    assert app.post("/dividends", json=said).status_code == 204
    assert listed(app) == [(70, 30, 100, True)]

    def income_and_assets() -> list[Decimal]:
        income = report(app, "income-statement", **PERIOD)
        sheet = report(app, "balance-sheet", as_of_date=PERIOD["end_date"])
        assert sheet["is_balanced"]
        return [*figures(income, "total_income", "total_expenses"), Decimal(sheet["total_assets"])]

    assert income_and_assets() == [200, 60, 140]
    # Deleted, the money that it moved goes with it.
    assert app.delete(f"/dividends/{app.get('/dividends').json()['items'][0]['id']}").status_code == 204
    assert (listed(app), income_and_assets()) == ([], [0, 0, 0])

    # On the account of a statement that lists it a day later, it counts once.
    upload(app, "dollars.csv", EXPORT)
    read_files(app)
    booked(app)
    assert app.post("/dividends", json=said | {"account_id": bank_account(app)["id"]}).status_code == 204
    assert listed(app) == [(70, 30, 100, True)]
    assert income_and_assets() == [200, 60, 2140]
