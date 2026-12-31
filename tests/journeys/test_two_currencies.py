"""One account number that holds two currencies: an export with the balance after each row, and a statement that the
reading lists as one entry for each currency. Every figure is invented."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_file_page import judged_as, sheets
from test_to_confirm import open_points, upload_all

COMBINED = (
    b"Account,111-222-333\n"
    b"Date,Details,Amount,Currency,Balance\n"
    b"2026-05-02,PAY ACME,1000.00,SGD,1100.00\n"
    b"2026-05-05,FUND DIVIDEND,50.00,USD,250.00\n"
    b"2026-05-07,CORNER BAKERY,-60.00,SGD,1040.00\n"
    b"2026-05-09,PAGE TURNER,-30.00,USD,220.00\n"
)
LAYOUT = {
    "header_line": 1,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "in",
    "currency_column": 3,
    "balance": 4,
    "account_cell": [0, 1],
}
SAID = {
    "PAY ACME": "SALARY",
    "FUND DIVIDEND": "INVESTMENT_INCOME",
    "CORNER BAKERY": "DINING",
    "PAGE TURNER": "SHOPPING",
}


@pytest.mark.uc("UC-08")
def test_an_export_of_two_currencies_is_one_balance_of_each_and_one_total(start, sign_in, work, model, read_files):
    model.judges = judged_as(SAID)
    model.says("CORNER BAKERY", LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2026-05-01", "rate": "2"}).status_code == 204

    upload_all(app, read_files, {"combined.csv": COMBINED})

    assert open_points(app) == []
    sheet = report(app, "balance-sheet", as_of_date="2026-05-31")
    held = {
        line["source_currency"]: (Decimal(line["native_amount"]), Decimal(line["amount"])) for line in sheet["assets"]
    }
    assert held == {"SGD": (1040, 1040), "USD": (220, 440)}
    assert (sheet["is_balanced"], Decimal(sheet["total_assets"])) == (True, 1480)
    income = report(app, "income-statement", start_date="2026-05-01", end_date="2026-05-31")
    assert (Decimal(income["total_income"]), Decimal(income["total_expenses"])) == (1100, 120)


def entry(currency: str, opening: str, closing: str, *rows: dict) -> dict:
    said = {"account_number": "999-888-6021", "currency": currency, "transactions": list(rows)}
    return said | {"opening_balance": opening, "closing_balance": closing}


INTEREST = {"date": "2026-01-20", "description": "FUND DIVIDEND", "amount": "10.00", "direction": "IN"}


@pytest.mark.uc("UC-03")
@pytest.mark.parametrize(("rows", "dollars", "total", "earned"), [([], 200, 2300, 0), ([INTEREST], 210, 2370, 70)])
def test_two_entries_of_one_number_are_each_booked_in_their_own_currency(
    start, sign_in, work, model, rows, dollars, total, earned
):
    # A row that names no currency, as these, is of that of its entry.
    paid = {"date": "2026-01-12", "description": "CORNER BAKERY", "amount": "100.00", "direction": "OUT"}
    month = {"institution": "Invented Bank", "period_start": "2026-01-01", "period_end": "2026-01-31"}
    yuan = entry("CNY", "1000.00", "900.00", paid)
    model.sees = lambda pictures: month | {"accounts": [yuan, entry("USD", "200.00", f"{dollars}.00", *rows)]}
    model.judges = judged_as(SAID)
    work(**model.settings)
    app = sign_in(start())
    assert app.patch("/settings", json={"base_currency": "CNY"}).status_code == 200
    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2025-12-31", "rate": "7"}).status_code == 204

    upload(app, "january.pdf", sheets("january"))
    booked(app)

    sheet = report(app, "balance-sheet", as_of_date="2026-01-31")
    held = {of["source_currency"]: (Decimal(of["native_amount"]), Decimal(of["amount"])) for of in sheet["assets"]}
    assert held == {"CNY": (900, 900), "USD": (dollars, dollars * 7)}
    assert (sheet["is_balanced"], Decimal(sheet["total_assets"])) == (True, total)
    income = report(app, "income-statement", start_date="2026-01-01", end_date="2026-01-31")
    found = [Decimal(income[name]) for name in ("total_income", "total_expenses", "unexplained", "net_income")]
    assert found == [earned, 100, 0, earned - 100]
