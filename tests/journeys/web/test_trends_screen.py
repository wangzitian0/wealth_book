"""Money over time, in a browser: net worth as a line on the balance sheet, income and spending of each month as bars
on the income statement."""

from datetime import datetime

import pytest
from playwright.sync_api import Page, expect
from test_reports import CHARGED_IN_FEBRUARY, HOME, LAYOUT, judges
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    PHONE,
    assert_no_sideways_scroll,
    drop,
    page,
    sign_up,
    web,
)


@pytest.mark.uc("UC-40", "UC-44")
def test_net_worth_and_the_months_of_a_period_are_drawn_and_say_their_amounts(page: Page, work, model):  # noqa: F811
    model.judges = judges
    model.says("Home account of", LAYOUT | {"currency": "SGD"})
    work(**model.settings)
    page.clock.set_fixed_time(datetime(2026, 3, 15))  # a day of the year of the files is written without its year
    sign_up(page)
    drop(page, {"january.csv": HOME, "february.csv": CHARGED_IN_FEBRUARY})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(2, timeout=120_000)

    page.goto("/balance-sheet?start=2025-01-01&end=2026-02-28")
    worth = page.get_by_role("region", name="净资产走势")
    worth.get_by_role("button", name="2月28日: 净资产 SGD 347.00").hover()
    expect(worth.get_by_role("status")).to_contain_text("SGD 347.00")
    worth.get_by_text("看数字").click()
    expect(worth.get_by_role("row", name="1月31日 500.00")).to_be_visible()
    page.set_viewport_size(PHONE)
    assert_no_sideways_scroll(page)

    page.goto("/income-statement?start=2026-01-01&end=2026-02-28")
    months = page.get_by_role("region", name="逐月对比")
    expect(months.get_by_role("list", name="Legend")).to_contain_text("支出")
    months.get_by_role("button", name="2026年2月").focus()
    expect(months.get_by_role("status")).to_contain_text("支出 SGD 153.00")
    assert_no_sideways_scroll(page)
