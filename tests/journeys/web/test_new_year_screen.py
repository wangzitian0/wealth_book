"""The pages in the first days of a year: a month that has not ended is not missing, and what opens speaks of the latest
year with data. The exports are invented."""

from datetime import datetime

from playwright.sync_api import expect
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    booked,
    drop,
    page,
    sign_up,
    web,
)
from test_to_confirm import a_model_of_these_files, export

# One account ends with December; the statement of the other one reaches the first day of January.
FILES = {
    "december.csv": export(
        "Everyday account of", "111-222-333", "2026-12-01", "2026-12-31", "100.00", "60.00", "2026-12-09,QR 7F3K,-40.00"
    ),
    "dollars.csv": export(
        "Dollar account of", "444-555-666", "2026-12-08", "2027-01-01", "600.00", "560.00",
        "2027-01-01,ZB TRADING,-40.00",
    ),
}  # fmt: skip


def test_a_month_that_has_not_ended_is_not_missing(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    rates.closes["USDSGD"] = "2"
    work(**model.settings, **rates.settings)
    page.clock.set_fixed_time(datetime(2027, 1, 2))
    sign_up(page)
    drop(page, FILES)
    expect(booked(page.get_by_role("list", name="Files", exact=True))).to_have_count(len(FILES), timeout=120_000)

    nav = page.get_by_role("navigation", name="Main")
    nav.get_by_role("link", name="Home").click()
    expect(page.get_by_role("region", name="Statement coverage")).to_contain_text("1/12 months complete")
    nav.get_by_role("link", name="Chat").click()
    expect(page.get_by_role("main")).to_contain_text("1/12 months of 2026 have all their statements.")
    page.goto("/balance-sheet")
    expect(page.get_by_role("main")).to_contain_text("Total assets")
    expect(page.get_by_role("main")).not_to_contain_text("Statements are missing")
    page.goto("/coverage")
    expect(page.get_by_role("region", name="Statement coverage")).to_contain_text("No statement is missing.")
