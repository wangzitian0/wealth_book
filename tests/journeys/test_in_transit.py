"""Money that left one own account at the end of a period and arrives at the other in the next one. The exports are
invented; every figure is their arithmetic."""

from decimal import Decimal

import pytest
from household_books import report
from test_disclosures import frozen
from test_file_page import judged_as
from test_to_confirm import LAYOUT, export, open_points, upload_all

DAYS = ("2026-01-01", "2026-02-28")
TRANSFER = {
    "everyday.csv": export(
        "Everyday account of", "111-222-333", *DAYS, "1000.00", "500.00", "2026-01-30,TRANSFER TO SAVINGS,-500.00"
    ),
    "savings.csv": export(
        "Savings account of", "444-555-666", *DAYS, "200.00", "700.00", "2026-02-02,TRANSFER FROM EVERYDAY,500.00"
    ),
}


def a_model_of_the_transfer(model) -> None:
    model.judges = judged_as({"TRANSFER TO SAVINGS": "TRANSFER", "TRANSFER FROM EVERYDAY": "TRANSFER"})
    model.says("Everyday account of", LAYOUT)
    model.says("Savings account of", LAYOUT)


@pytest.mark.uc("UC-28")
def test_money_on_its_way_at_the_end_of_a_period_is_on_the_reports_of_that_day(start, sign_in, work, model, read_files):
    """S9: out in one month and in in the next is in transit at the month's end, and net worth does not change."""
    a_model_of_the_transfer(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, TRANSFER)
    assert open_points(app) == []

    def held(day: str) -> tuple:
        sheet = report(app, "balance-sheet", as_of_date=day)
        assert sheet["is_balanced"]
        lines = {line["name"]: Decimal(line["amount"]) for line in sheet["assets"]}
        return lines, Decimal(sheet["total_assets"])

    # At the end of January the money is in neither account, and in the total all the same.
    assert held("2026-01-31") == ({"2333": 500, "5666": 200, "Money in transit": 500}, 1200)
    assert held("2026-02-28") == ({"2333": 500, "5666": 700}, 1200)

    january = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
    # Net worth is the same whether the money has arrived or not: nothing made it change.
    over = report(app, "overview", **january)
    assert Decimal(over["change_in_net_assets"]) == 0
    assert {Decimal(value) for value in over["change_parts"].values()} == {0}
    income = report(app, "income-statement", **january)
    assert (Decimal(income["total_income"]), Decimal(income["total_expenses"])) == (0, 0)
    assert Decimal(report(app, "cash-flow", **january)["summary"]["ending_cash"]) == 1200
    # A package of the month keeps the line.
    kept = frozen(app, january)["document"]["balance_sheet"]["assets"]
    assert {line["name"]: Decimal(line["amount"]) for line in kept}["Money in transit"] == 500
