"""A payslip and a loan statement say more than the one payment that the bank lists: a person types what it was made of,
and the money counts once. Every name and number is invented."""

from decimal import Decimal

import pytest
from household_books import report
from test_accounts import make
from test_journal import account, bank_account, on_day, type_entry
from test_to_confirm import LAYOUT, export, open_points, upload_all

ACCOUNT = ("Everyday account of", "111-222-333")
SAID = {"PAY ACME": "SALARY", "LOAN 7781": "LOAN_PRINCIPAL"}


def a_model(model) -> None:
    model.judges = lambda payers: [
        {"index": of["index"], "category": SAID[of["text"]], "why": "printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT)


def amounts(lines: list[dict]) -> dict[str, Decimal]:
    return {of["name"]: Decimal(of["amount"]) for of in lines}


@pytest.mark.uc("UC-24")
def test_a_payslip_splits_the_net_pay_into_gross_tax_and_retirement(start, sign_in, work, model, read_files):
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    may = export(*ACCOUNT, "2026-05-01", "2026-05-31", "1000.00", "5000.00", "2026-05-08,PAY ACME,4000.00")
    upload_all(app, read_files, {"may.csv": may})
    bank = bank_account(app)["id"]
    salary = account(app, "Income - Salary")["id"]
    fund = make(app, "Retirement fund", "asset", kind="investment")
    tax = make(app, "Income tax", "expense")

    typed = type_entry(
        app,
        "2026-05-08",
        "Payslip May",
        (bank, "debit", "4000"),
        (fund, "debit", "1000"),
        (tax, "debit", "500"),
        (salary, "credit", "5500"),
    )
    assert typed.status_code == 201, typed.text

    assert [of["memo"] for of in on_day(app, "2026-05-08")] == ["Payslip May"]  # the row's own entry is gone
    period = {"start_date": "2026-05-01", "end_date": "2026-05-31"}
    statement = report(app, "income-statement", **period)
    assert amounts(statement["income"]) == {"Income - Salary": 5500}
    assert amounts(statement["expenses"]) == {"Income tax": 500}
    sheet = report(app, "balance-sheet", as_of_date="2026-05-31")
    assert (sheet["is_balanced"], amounts(sheet["assets"])) == (True, {"2333": 5000, "Retirement fund": 1000})
    summary = report(app, "cash-flow", **period)["summary"]
    assert [Decimal(summary[f"{of}_activities"]) for of in ("operating", "investing")] == [5000, -1000]
    assert not [of for of in open_points(app) if of["kind"] == "difference"]
