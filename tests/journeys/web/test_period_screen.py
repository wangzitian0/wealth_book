"""The one period of the header, which home, the audit and the statements share, and the audit narrowed by a category.
The files are invented."""

import pytest
from playwright.sync_api import expect
from test_screens import PHONE, drop, page, sign_up, web  # noqa: F401
from test_to_confirm import FILES, a_model_of_these_files


@pytest.mark.uc("UC-31", "UC-53")
def test_a_period_that_is_chosen_stays_from_page_to_page_and_the_audit_is_narrowed(page, work, model):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings)
    page.set_viewport_size(PHONE)
    sign_up(page)
    drop(page, {"january.csv": FILES["january.csv"]})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    page.goto("/")
    # It opens on the month that the files reach, once the server has said which that is.
    expect(page.get_by_role("button", name="Jan 2026", exact=True)).to_be_visible()
    grain = page.get_by_role("group", name="Period length")
    grain.get_by_role("button", name="Quarter").click()
    quarter = page.get_by_role("button", name="Q1 2026")
    expect(quarter).to_be_visible()
    page.locator('main a[href^="/income-statement"]').first.click()
    expect(page).to_have_url("/income-statement?start=2026-01-01&end=2026-03-31")
    page.get_by_role("link", name="Audit").click()
    expect(quarter).to_be_visible()

    listed = page.get_by_label("Listed")
    expect(listed).to_contain_text("transaction")
    page.get_by_role("button", name="Filter by label").click()
    sheet = page.get_by_role("dialog", name="Filter by label")
    sheet.get_by_role("button", name="Income", exact=True).click()
    sheet.get_by_role("button", name="Close").click()
    expect(page).to_have_url("/transactions?node=income")
    expect(listed).to_have_text("1 transaction · income less spending +SGD 1,000.00")

    # All of the time is there to choose, and a period again.
    quarter.click()
    page.get_by_role("dialog").get_by_role("button", name="All time").click()
    expect(page).to_have_url("/transactions?node=income&month=all")
    expect(page.get_by_role("button", name="All time")).to_be_visible()
