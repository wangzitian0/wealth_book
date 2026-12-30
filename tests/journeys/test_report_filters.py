"""The reports with something left out: the income statement of one side or of some categories. The books are those of
`test_packages`: 10 dollars of interest at 1.25, and fees of 10 and of 30 dollars at the same rate."""

from decimal import Decimal

import pytest
from household_books import report
from test_exports import exported
from test_packages import JANUARY, a_month_of_books, amounts


def shown(app, **asked: object) -> tuple[list[tuple], list[Decimal], list[list[Decimal]]]:
    """The lines of the income statement of January, its totals, and the totals of each month."""
    found = report(app, "income-statement", **JANUARY, **asked)
    names = ("total_income", "total_expenses", "net_income")
    lines = sorted((of["name"], of["source_currency"]) for of in [*found["income"], *found["expenses"]])
    totals = [Decimal(found[name]) for name in names]
    months = [[Decimal(month[name]) for name in names] for month in found["trends"]]
    return lines, totals, months


@pytest.mark.uc("UC-31")
def test_the_income_statement_is_of_one_side_or_of_some_categories_where_asked(
    start, sign_in, work, model, read_files
):
    app, _ = a_month_of_books(start, sign_in, work, model, read_files)
    interest, fees = ("Income - Interest", "USD"), [("Expense - Fees", "SGD"), ("Expense - Fees", "USD")]
    everything = ([*fees, interest], [Decimal("12.5"), Decimal("47.5"), -35])
    assert shown(app)[:2] == everything

    spent = (fees, [0, Decimal("47.5"), Decimal("-47.5")])
    assert shown(app, account_type="expense") == (*spent, [spent[1]])
    earned = ([interest], [Decimal("12.5"), 0, Decimal("12.5")])
    assert shown(app, account_type="income") == (*earned, [earned[1]])
    assert shown(app, tags=["INTEREST"]) == (*earned, [earned[1]])
    assert shown(app, tags=["INTEREST", "FEES"])[:2] == everything
    assert shown(app, tags=["INTEREST"], account_type="expense")[:2] == ([], [0, 0, 0])
    assert app.get("/reports/income-statement", params={"account_type": "asset"}).status_code == 422

    # All that there is to choose from, whatever is chosen.
    assert report(app, "income-statement", **JANUARY, account_type="income")["categories"] == ["FEES", "INTEREST"]

    # The export is of what is shown.
    rows = exported(app, "income_statement", JANUARY, account_type="expense")
    assert [(name, amount) for name, amount, _ in amounts(rows, "income_statement")] == [
        ("Expense - Fees", 10),
        ("Expense - Fees", Decimal("37.5")),
        ("Total income", 0),
        ("Total expenses", Decimal("47.5")),
        ("Net income", Decimal("-47.5")),
    ]
