"""The reports with something left out: the income statement of one side or of some categories, and the balance sheet
without what cannot be had. The books are those of `test_packages`: 10 dollars of interest at 1.25, and fees of 10
and of 30 dollars at the same rate."""

from decimal import Decimal

import pytest
from household_books import report
from test_exports import exported
from test_journal import type_entry
from test_packages import JANUARY, a_month_of_books, amounts
from test_valuations import typed

DAY = JANUARY["end_date"]


def shown(app, **asked: object) -> tuple[list[tuple], list[Decimal], list[list[Decimal]]]:
    """The lines of the income statement of January, its totals, and the totals of each month."""
    found = report(app, "income-statement", **JANUARY, **asked)
    names = ("total_income", "total_expenses", "net_income")
    lines = sorted((of["name"], of["source_currency"]) for of in [*found["income"], *found["expenses"]])
    totals = [Decimal(found[name]) for name in names]
    months = [[Decimal(month[name]) for name in names] for month in found["trends"]]
    return lines, totals, months


@pytest.mark.uc("UC-31")
def test_the_income_statement_is_of_one_side_or_of_some_categories_where_asked(start, sign_in, work, model, read_files):
    app, _ = a_month_of_books(start, sign_in, work, model, read_files)
    interest, fees = ("Income - Interest", "USD"), [("Expense - Fees (SGD)", "SGD"), ("Expense - Fees (USD)", "USD")]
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
        ("Expense - Fees (SGD)", 10),
        ("Expense - Fees (USD)", Decimal("37.5")),
        ("Total income", 0),
        ("Total expenses", Decimal("47.5")),
        ("Operating profit", Decimal("-47.5")),
        ("Net profit", Decimal("-47.5")),
    ]


@pytest.mark.uc("UC-37")
def test_the_reports_leave_out_what_cannot_be_had_where_asked(start, sign_in, work, model, read_files):
    app, _ = a_month_of_books(start, sign_in, work, model, read_files)
    before = report(app, "balance-sheet", as_of_date=DAY)
    typed(app, kind="rsu", name="Orchard grant", day=DAY, currency="SGD", value="400")
    # A loan in the books that names a typed property is owed on it, so it goes with it.
    typed(app, kind="property_value", name="Harbour flat", day=DAY, currency="SGD", value="900")
    loan = app.post("/accounts", json={"name": "Harbour flat loan", "type": "liability", "currency": "SGD"})
    assert loan.status_code == 201, loan.text
    drawer = app.post("/accounts", json={"name": "Cash in the drawer", "type": "asset", "currency": "SGD"})
    assert drawer.status_code == 201, drawer.text
    owed = type_entry(app, DAY, "Borrowed", (drawer.json()["id"], "debit", "300"), (loan.json()["id"], "credit", "300"))
    assert owed.status_code == 201, owed.text

    def sheet(**asked: str) -> tuple:
        found = report(app, "balance-sheet", as_of_date=DAY, **asked)
        assert found["is_balanced"], found
        names = {of["name"] for side in ("assets", "liabilities") for of in found[side]}
        figures = ("total_assets", "total_liabilities", "net_assets", "restricted_assets")
        return names & {"Harbour flat loan", "Harbour flat (property)", "Orchard grant (restricted stock units)"}, [
            Decimal(found[name]) for name in figures
        ]

    everything = Decimal(before["total_assets"]) + 1600
    assert sheet() == (
        {"Harbour flat loan", "Harbour flat (property)", "Orchard grant (restricted stock units)"},
        [everything, 300, everything - 300, 1300],
    )
    # Without them: the grant and the flat are on no line, and neither is the loan of the flat.
    had = everything - 1300
    assert sheet(include_restricted="false") == (set(), [had, 0, had, 0])

    without = {"include_restricted": "false"}
    overview = report(app, "overview", **JANUARY, **without)
    assert Decimal(overview["balance_sheet"]["net_assets"]) == had
    points = report(app, "net-worth", **JANUARY, **without)["points"]
    assert Decimal(points[-1]["net_assets"]) == had
    rows = exported(app, "balance_sheet", {"as_of_date": DAY}, **without)
    assert ("Net assets", had, "") in amounts(rows, "balance_sheet")
    assert not [row for row in rows if "Harbour" in row["line"] or "Orchard" in row["line"]]
