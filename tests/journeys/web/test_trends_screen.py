"""The top of the three statements, in a browser: three numbers, and a chart by day of a month, by week of a quarter and
by month of a year, with what no statement covers drawn hollow. Every name and figure is invented."""

from datetime import datetime

import pytest
from playwright.sync_api import Page, expect
from test_reports import CHARGED_IN_FEBRUARY, HOME, LAYOUT, judges
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    PHONE,
    assert_no_sideways_scroll,
    booked,
    drop,
    page,
    sign_up,
    web,
)

MONTH = "start=2026-02-01&end=2026-02-28"
QUARTER = "start=2026-01-01&end=2026-03-31"
YEAR = "start=2026-01-01&end=2026-12-31"

# Of each statement: the name of its chart, its three numbers in each period, and a bucket of each period as it is said.
STATEMENTS = {
    "/balance-sheet": (
        "Assets, liabilities and net worth",
        ("Net worth", "Total liabilities", "Total assets"),
        {
            MONTH: (("347.00", "0.00", "347.00"), 28, "Feb 10, 2026: Assets SGD 347.00, Liabilities SGD 0.00"),
            QUARTER: (("347.00", "0.00", "347.00"), 14, "Feb 9, 2026 – Feb 15, 2026: Assets SGD 347.00"),
            YEAR: (("347.00", "0.00", "347.00"), 12, "Mar 2026: No statement, Assets SGD 347.00"),
        },
    ),
    "/income-statement": (
        "Income and spending",
        ("Income", "Spending", "Net"),
        {
            MONTH: (("0.00", "153.00", "-153.00"), 28, "Feb 10, 2026: Income SGD 0.00, Spending SGD 153.00"),
            QUARTER: (
                ("0.00", "163.00", "-163.00"),
                14,
                "Feb 9, 2026 – Feb 15, 2026: Income SGD 0.00, Spending SGD 153.00",
            ),
            YEAR: (("0.00", "163.00", "-163.00"), 12, "Mar 2026: No statement"),
        },
    ),
    "/cash-flow": (
        "Money in and out",
        ("Money in", "Money out", "Net"),
        {
            MONTH: (("0.00", "153.00", "-153.00"), 28, "Feb 10, 2026: Money in SGD 0.00, Money out SGD 153.00"),
            QUARTER: (
                ("0.00", "163.00", "-163.00"),
                14,
                "Feb 9, 2026 – Feb 15, 2026: Money in SGD 0.00, Money out SGD 153.00",
            ),
            YEAR: (("0.00", "163.00", "-163.00"), 12, "Mar 2026: No statement"),
        },
    ),
}


def written(amount: str) -> str:
    return f"-SGD {amount[1:]}" if amount.startswith("-") else f"SGD {amount}"


@pytest.mark.uc("UC-40", "UC-44")
def test_each_statement_shows_three_numbers_and_buckets_finer_than_its_period(page: Page, work, model):  # noqa: F811
    model.judges = judges
    model.says("Home account of", LAYOUT | {"currency": "SGD"})
    work(**model.settings)
    page.clock.set_fixed_time(datetime(2026, 3, 15))  # the same today on every run, after the days of the files
    sign_up(page)
    drop(page, {"january.csv": HOME, "february.csv": CHARGED_IN_FEBRUARY})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(2, timeout=120_000)

    for address, (title, names, periods) in STATEMENTS.items():
        for period, (amounts, count, bucket) in periods.items():
            page.goto(f"{address}?{period}")
            summary = page.get_by_label("Summary", exact=True)
            expect(summary.locator("dt")).to_have_text(list(names))
            expect(summary.locator("dd")).to_have_text([written(of) for of in amounts])
            chart = page.get_by_role("region", name=title, exact=True)
            buckets = chart.get_by_role("button")
            expect(buckets).to_have_count(count)
            chart.get_by_role("button", name=bucket).focus()
            expect(chart.get_by_role("status")).to_be_visible()
            page.screenshot(
                path=f"/tmp/claude-1000/s/326454141440/scratchpad/{address[1:]}-{count}.png", full_page=True
            )
            expect(chart.get_by_role("list", name="Legend")).to_contain_text(
                names[1] if address != "/balance-sheet" else "Liabilities"
            )

    # March has no statement: its bars are outlines, and no bar of it says zero.
    march = page.get_by_role("region", name="Money in and out").get_by_role("button", name="Mar 2026: No statement")
    expect(march.locator('[data-hollow="true"]')).to_have_count(2)

    # The figures of the buckets are also a table.
    page.goto(f"/balance-sheet?{YEAR}")
    chart = page.get_by_role("region", name="Assets, liabilities and net worth")
    chart.get_by_text("Show figures").click()
    expect(chart.get_by_role("row", name="Jan 2026 500.00 0.00 500.00")).to_be_visible()
    page.set_viewport_size(PHONE)
    assert_no_sideways_scroll(page)
