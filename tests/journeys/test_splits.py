"""A payslip and a loan statement say more than the one payment that the bank lists: a person types what it was made of,
and the money counts once. Every name and number is invented."""

from decimal import Decimal

import pytest
from household_books import report
from test_accounts import make
from test_journal import account, bank_account, journal, on_day, type_entry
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
    # The figure leads to what was typed, and through it to the row and the file of the bank.
    line = {"account_id": salary, "currency": "SGD"}
    (behind,) = app.get("/reports/income-statement/entries", params=period | line).json()["items"]
    assert (behind["memo"], behind["typed"]) == ("Payslip May", True)
    assert [(of["file_name"], of["row"]["text"]) for of in behind["sources"]] == [("may.csv", "PAY ACME")]
    sheet = report(app, "balance-sheet", as_of_date="2026-05-31")
    assert (sheet["is_balanced"], amounts(sheet["assets"])) == (True, {"2333": 5000, "Retirement fund": 1000})
    # What came in before anything was taken from it, and what was taken: they leave the 5000 that reached the bank.
    lines = report(app, "cash-flow", **period)["lines"]
    assert sorted(Decimal(of["amount"]) for of in lines) == [-1500, 5500]
    assert not [of for of in open_points(app) if of["kind"] == "difference"]


@pytest.mark.uc("UC-25")
def test_a_loan_instalment_is_split_into_principal_and_interest(start, sign_in, work, model, read_files):
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    months = {
        "may.csv": export(*ACCOUNT, "2026-05-01", "2026-05-31", "5000.00", "3000.00", "2026-05-03,LOAN 7781,-2000.00"),
        "june.csv": export(*ACCOUNT, "2026-06-01", "2026-06-30", "3000.00", "1000.00", "2026-06-03,LOAN 7781,-2000.00"),
    }
    upload_all(app, read_files, months)
    bank = bank_account(app)["id"]
    loan = account(app, "Loans Payable")["id"]
    interest = make(app, "Loan interest", "expense")
    opened = app.put("/accounts/opening-balances", json={"day": "2026-05-01", "balances": {loan: "300000"}})
    assert opened.status_code == 204, opened.text

    def split(day: str, principal: str, paid: str):
        lines = ((loan, "debit", principal), (interest, "debit", paid), (bank, "credit", "2000"))
        return type_entry(app, day, "Instalment", *lines)

    assert split("2026-05-03", "1200", "799").status_code == 422  # it does not add up to what was paid
    assert split("2026-05-03", "1200", "800").status_code == 201
    wrong = split("2026-06-03", "1302.30", "697.70")
    assert app.post(f"/journal-entries/{wrong.json()['id']}/void", json={"reason": "Misread"}).status_code == 204
    assert split("2026-06-03", "1203.20", "796.80").status_code == 201

    assert [of["typed"] for of in journal(app) if of["day"] in ("2026-05-03", "2026-06-03")] == [True, True]
    # Each instalment moved own money into the loan, and its interest is spending: what left the bank is what moved.
    listed = app.get("/transactions", params={"start": "2026-05-03", "end": "2026-06-03"}).json()["items"]
    assert [(of["transfer"], [Decimal(each["amount"]) for each in of["moved"]]) for of in listed] == [
        (False, [-2000]),
        (False, [-2000]),
    ]
    sheet = report(app, "balance-sheet", as_of_date="2026-06-30")
    assert (sheet["is_balanced"], amounts(sheet["liabilities"])) == (True, {"Loans Payable": Decimal("297596.80")})
    assert amounts(sheet["assets"]) == {"2333": 1000}
    period = {"start_date": "2026-05-01", "end_date": "2026-06-30"}
    assert amounts(report(app, "income-statement", **period)["expenses"]) == {"Loan interest": Decimal("1596.80")}
    lines = report(app, "cash-flow", **period)["lines"]
    # The interest and the principal that left the bank, each apart.
    assert sorted(Decimal(of["amount"]) for of in lines) == [Decimal("-2403.20"), Decimal("-1596.80")]
    assert not [of for of in open_points(app) if of["kind"] == "difference"]
