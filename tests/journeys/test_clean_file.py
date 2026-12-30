"""A clean file: its rows reach its balances and each payer is known. A person uploads it and has nothing left to do.
Every name and figure is invented."""

from decimal import Decimal

import pytest
from household_books import report
from test_file_page import book_rows, judged_as, sheets
from test_quality import quality
from test_to_confirm import LAYOUT, export, open_points, upload_all

APRIL = {"start_date": "2026-04-01", "end_date": "2026-04-30"}
EXPORT = export(
    "Everyday account of", "111-222-333", "2026-04-01", "2026-04-30", "500.00", "1440.00",
    "2026-04-02,PAY ACME,1000.00",
    "2026-04-09,CORNER BAKERY,-60.00",
)  # fmt: skip
# What the model reads of the pages of a statement of another account.
PAGES = {
    "institution": "Invented Bank",
    "period_start": "2026-04-01",
    "period_end": "2026-04-30",
    "accounts": [
        {
            "account_number": "444-555-666",
            "currency": "SGD",
            "opening_balance": "200.00",
            "closing_balance": "188.00",
            "transactions": [
                {"date": "2026-04-12", "description": "PAGE TURNER", "amount": "12.00", "direction": "OUT"}
            ],
        }
    ],
}
SAID = {"PAY ACME": "SALARY", "CORNER BAKERY": "DINING", "PAGE TURNER": "SHOPPING"}


def a_model_of_the_clean_files(model) -> None:
    model.judges = judged_as(SAID)
    model.says("Everyday account of", LAYOUT)
    model.sees = lambda pictures: PAGES


@pytest.mark.uc("UC-19")
def test_a_clean_export_and_a_clean_statement_leave_nothing_to_do(start, sign_in, work, model, read_files):
    a_model_of_the_clean_files(model)
    app = sign_in(start())
    work(**model.settings)

    files = upload_all(app, read_files, {"april.csv": EXPORT, "april.pdf": sheets("April")})

    state = {name: (of["stage"], of["booked"], of["reason"], of["asks"]) for name, of in files.items()}
    assert state == dict.fromkeys(("april.csv", "april.pdf"), ("read", True, None, []))
    # Nothing is open, and no line of either file waits for a word.
    assert open_points(app) == []
    said = [row["category"] for of in files.values() for row in book_rows(app, of["id"])]
    assert sorted(said) == ["DINING", "SALARY", "SHOPPING"]
    accounts = app.get("/accounts").json()["items"]
    assert accounts and all(of["confirmed"] for of in accounts)

    sheet = report(app, "balance-sheet", as_of_date=APRIL["end_date"])
    assert (sheet["is_balanced"], Decimal(sheet["total_assets"])) == (True, 1628)
    income = report(app, "income-statement", **APRIL)
    assert (Decimal(income["total_income"]), Decimal(income["total_expenses"])) == (1000, 72)
    lines = sheet["assets"] + sheet["liabilities"] + sheet["equity"] + income["income"] + income["expenses"]
    assert lines and all(of["confirmed"] for of in lines)

    clean = {"equation": (40, 0), "balances": (25, 0), "categories": (20, 0), "files": (15, 0)}
    assert quality(app, APRIL["end_date"]) == (100, "A", clean)
    package = app.get("/reports/packages/status", params=APRIL)
    assert package.status_code == 200, package.text
    assert (package.json()["readiness"], package.json()["open_points"]) == ({"state": "ready", "blockers": []}, [])
