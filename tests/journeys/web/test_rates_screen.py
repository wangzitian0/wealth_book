"""The exchange rates in a browser: a person reads what prices a currency and who uses it, sets the close of a day, and
reads it under the line of the balance sheet. The statement and the closes are invented."""

import re

import pytest
from playwright.sync_api import expect
from test_file_page import judged_as
from test_foreign_money import CLOSES, DOLLARS, INTEREST
from test_screens import (  # noqa: F401 (the journeys' fixtures)
    PHONE,
    assert_fields_stand_apart,
    assert_no_sideways_scroll,
    booked,
    drop,
    page,
    sign_up,
    web,
)


@pytest.mark.uc("UC-30")
def test_a_person_reads_the_rates_and_sets_the_close_of_a_day(page, work, model, rates):  # noqa: F811
    model.says("Dollar account of", DOLLARS)
    model.judges = judged_as({"INTEREST": "INTEREST_INCOME"})
    rates.closes["USDSGD"] = CLOSES
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"dollars.csv": INTEREST})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(1, timeout=120_000)

    # On a phone the page is one of those under More.
    page.set_viewport_size(PHONE)
    nav = page.get_by_role("navigation", name="Main")
    nav.get_by_role("link", name="More").click()
    page.get_by_role("main").get_by_role("link", name="Exchange rates").click()
    # The list says of each currency what prices it today; its own page has the rest.
    listed = page.get_by_role("main").get_by_role("link", name=re.compile("^USD"))
    expect(listed).to_contain_text("Close of Feb 27, 2026, fetched")
    expect(listed).to_contain_text("In use by 8999")
    expect(listed).to_contain_text("1.5")
    assert_no_sideways_scroll(page)
    listed.click()
    dollar = page.get_by_role("region", name="USD")
    expect(dollar).to_contain_text("1.5 SGD")
    closes = page.get_by_role("region", name="Closes")
    expect(closes.get_by_role("row").filter(has_text="Jan 30, 2026")).to_contain_text("fetched")

    page.get_by_role("button", name="Change the close of Feb 27, 2026").click()
    form = page.get_by_role("form", name="Set a close for USD")
    # A day that nobody set has nothing to take back.
    expect(form.get_by_role("button", name="Take mine back, use the fetched one")).to_have_count(0)
    form.get_by_label("1 USD in SGD").fill("1.6")
    assert_fields_stand_apart(form)
    # The rates that are read again do not come: the form says all the same that it saved, and closes. Until they have
    # come no close is changed, as its form would start from the one that was there before.
    held = []
    page.route(
        "**/api/exchange-rates",
        lambda route: held.append(route) if route.request.method == "GET" else route.fallback(),
    )
    form.get_by_role("button", name="Save").click()
    expect(form).to_have_count(0)
    change = page.get_by_role("button", name="Change the close of Feb 27, 2026")
    expect(change).to_be_disabled()
    assert held, "the rates were not held"
    page.unroute("**/api/exchange-rates")
    held[-1].fallback()
    expect(change).to_be_enabled()
    expect(dollar).to_contain_text("1.6 SGD")
    expect(dollar).to_contain_text("Close of Feb 27, 2026, set by you")
    assert_no_sideways_scroll(page)

    # The balance sheet says under the line its own amount, the close that prices it and the day of that close.
    page.goto("/balance-sheet?end=2026-02-28")
    assets = page.get_by_role("region", name="Total assets")
    expect(assets).to_contain_text("SGD 1,616.00")
    expect(assets).to_contain_text("USD 1,010.00 × 1.6 close of Feb 27, 2026")
    assert_no_sideways_scroll(page)

    # What a person set is taken back, and the fetched close counts again.
    page.goto("/rates?currency=USD")
    page.get_by_role("button", name="Change the close of Feb 27, 2026").click()
    form.get_by_role("button", name="Take mine back, use the fetched one").click()
    expect(dollar).to_contain_text("1.5 SGD")
    expect(dollar).to_contain_text("Close of Feb 27, 2026, fetched")
    expect(form).to_have_count(0)
