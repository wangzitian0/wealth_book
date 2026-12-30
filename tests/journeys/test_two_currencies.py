"""One export of one account that holds two currencies, with the balance after each row. Every figure is invented."""

from decimal import Decimal

import pytest
from household_books import report
from test_file_page import judged_as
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
