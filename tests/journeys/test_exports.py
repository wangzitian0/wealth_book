"""One report exported by itself as CSV. The books are those of `test_packages`."""

from decimal import Decimal

import pytest
from test_packages import JANUARY, a_month_of_books, amounts, export, freeze, table

END = {"as_of_date": JANUARY["end_date"]}
REPORTS = {"balance_sheet": END, "income_statement": JANUARY, "cash_flow": JANUARY}


def exported(app, report: str, days: dict, **asked: str) -> list[dict]:
    path = report.replace("_", "-")
    found = app.get(f"/reports/{path}/export", params=days | asked)
    assert found.status_code == 200, found.text
    assert found.headers["content-type"] == "text/csv; charset=utf-8"
    day = days.get("as_of_date") or f"{days['start_date']}-to-{days['end_date']}"
    currency = asked.get("currency", "SGD")
    assert found.headers["content-disposition"] == f'attachment; filename="{path}-{day}-{currency}.csv"'
    return table(found.text)


@pytest.mark.uc("UC-46")
def test_one_report_is_exported_as_the_table_that_a_package_holds_of_it(start, sign_in, work, model, read_files):
    app, _ = a_month_of_books(start, sign_in, work, model, read_files)
    whole = table(export(app, freeze(app, JANUARY)["id"], "csv").text)
    for report, days in REPORTS.items():
        rows = exported(app, report, days)
        assert rows == [row for row in whole if row["statement"] == report], report
    assert ("Total assets", 1725, "") in amounts(exported(app, "balance_sheet", END), "balance_sheet")

    # In dollars, at one dollar to 1.25.
    rows = exported(app, "balance_sheet", END, currency="USD")
    assert {row["currency"] for row in rows} == {"USD"}
    assert ("Total assets", Decimal(1380), "") in amounts(rows, "balance_sheet")
    assert app.get("/reports/holdings/export").status_code == 404
