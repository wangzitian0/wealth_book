"""A few cents that no row explains are written off with a typed entry. Every name and number is invented."""

from decimal import Decimal

import pytest
from household_books import report
from test_accounts import make
from test_journal import bank_account, spent, type_entry
from test_to_confirm import a_model_of_these_files, export, open_points, upload_all

# May opens two cents under the close of April, and June's one row does not quite reach the balance that June prints.
ACCOUNT = ("Everyday account of", "111-222-333")
MONTHS = {
    "april.csv": export(*ACCOUNT, "2026-04-01", "2026-04-30", "5000.00", "4000.00", "2026-04-02,RENT,-1000.00"),
    "may.csv": export(*ACCOUNT, "2026-05-01", "2026-05-31", "3999.98", "2999.98", "2026-05-02,RENT,-1000.00"),
    "june.csv": export(*ACCOUNT, "2026-06-01", "2026-06-30", "2999.98", "2900.00", "2026-06-15,GROCER,-99.95"),
}


def differences(app) -> list[tuple[str, Decimal]]:
    """The day and amount of each difference that is open."""
    return sorted((of["day"], Decimal(of["amount"])) for of in open_points(app) if of["kind"] == "difference")


@pytest.mark.uc("UC-31")
def test_a_person_writes_off_a_few_cents(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, MONTHS)
    bank = bank_account(app)["id"]
    cents = make(app, "Rounding differences", "expense")
    assert differences(app) == [("2026-05-01", Decimal("0.02")), ("2026-06-30", Decimal("0.03"))]
    assert spent(app, "2026-05-01", "2026-05-31") == 1000  # money between two statements is not yet spending

    # Each is written off on the day that the list shows for it.
    for day, amount in differences(app):
        entry = type_entry(app, day, "Written off", (cents, "debit", str(amount)), (bank, "credit", str(amount)))
        assert entry.status_code == 201, entry.text

    assert differences(app) == []
    sheet = report(app, "balance-sheet", as_of_date="2026-06-30")
    assert (sheet["is_balanced"], Decimal(sheet["total_assets"])) == (True, Decimal("2900.00"))
    assert spent(app, "2026-05-01", "2026-05-31") == Decimal("1000.02")
    assert spent(app, "2026-06-01", "2026-06-30") == Decimal("99.98")
    statement = report(app, "income-statement", start_date="2026-01-01", end_date="2026-06-30")
    assert [Decimal(of["amount"]) for of in statement["expenses"] if of["account_id"] == cents] == [Decimal("0.05")]
