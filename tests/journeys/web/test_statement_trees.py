"""The statements as the category tree, in a browser on a phone: a person adds a node of their own, puts a posting on it,
and reads the three statements, each a tree that opens in place. Every name and figure is invented."""

import re
from datetime import datetime

import pytest
from playwright.sync_api import Page, expect
from test_report_views_screen import MARCH, SPENDING
from test_reports import LAYOUT
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    PHONE,
    assert_no_sideways_scroll,
    booked,
    drop,
    page,
    preference,
    sign_up,
    total,
    web,
)
from test_values_screen import add_asset, revalue

SAID = {
    "SALARY ACME": "SALARY",
    "HARBOUR RENT": "HOUSING",
    "GREEN GROCER": "GROCERIES",
    "NOODLE BAR": "DINING",
    "SERVICE CHARGE": "FEES",
}


@pytest.mark.uc("UC-31", "UC-42")
def test_a_person_divides_a_category_and_reads_the_statements_as_trees(page: Page, work, model):  # noqa: F811
    model.judges = lambda payers: [
        {"index": of["index"], "category": SAID[of["text"]], "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    work(**model.settings)
    page.clock.set_fixed_time(datetime(2026, 4, 15))
    sign_up(page)
    drop(page, {"march.csv": SPENDING})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(booked(files)).to_have_count(1, timeout=120_000)
    page.set_viewport_size(PHONE)

    # A node of their own under a category, and a posting on it.
    page.goto("/classification")
    categories = page.get_by_role("region", name="Categories")
    for level in ("Spending", "Operating expenses"):  # the tree is shut until a level of it is opened
        categories.get_by_role("button", name=level, exact=True).click()
    categories.get_by_role("button", name="Add under Groceries").click()
    categories.get_by_label("Category name").fill("Vegetables")
    categories.get_by_role("button", name="Save").click()
    expect(categories.get_by_role("button", name="Delete Vegetables")).to_be_visible()
    assert_no_sideways_scroll(page)

    page.goto("/transactions?start=2026-03-01&end=2026-03-31")
    page.get_by_role("link", name="GREEN GROCER").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("GREEN GROCER")
    subject = page.get_by_role("region", name="Category")
    subject.get_by_role("button", name="Change category").click()
    form = page.get_by_role("form", name="Change category")
    form.get_by_role("button", name="Vegetables", exact=True).click()
    form.get_by_role("button", name="Save").click()
    expect(form).to_have_count(0)  # it shuts once the server has the answer; leaving before that drops the save
    expect(subject).to_contain_text("Groceries")

    # The income statement: the upper level of the standard is open, the small parts stand together.
    page.goto(f"/income-statement?{MARCH}")
    spent = page.get_by_role("region", name="Total spending")
    operating = spent.get_by_role("button", name="Operating expenses")
    expect(operating).to_have_attribute("aria-expanded", "true")
    expect(operating).to_contain_text("SGD 1,045.00")
    spent.get_by_role("button", name="3 other items").click()
    groceries = spent.get_by_role("button", name="Groceries")
    expect(groceries).to_contain_text("SGD 20.00")
    if groceries.get_attribute("aria-expanded") == "false":
        groceries.click()
    expect(spent.get_by_role("link", name="Vegetables")).to_contain_text("SGD 20.00")
    assert_no_sideways_scroll(page)

    # What a person opened stays, and only a leaf leads on.
    page.reload()
    vegetables = spent.get_by_role("link", name="Vegetables")
    expect(vegetables).to_be_visible()
    operating.click()
    expect(vegetables).to_have_count(0)
    page.reload()
    expect(operating).to_have_attribute("aria-expanded", "false")
    expect(page.get_by_role("dialog")).to_have_count(0)
    operating.click()
    vegetables.click()
    # One transaction alone is all there is to it: its page is where the line leads.
    expect(page).to_have_url(re.compile(r"/transactions/[0-9a-f-]+$"))
    expect(page.get_by_role("heading", level=1)).to_have_text("GREEN GROCER")
    page.get_by_role("button", name="Previous page").click()
    expect(vegetables).to_be_visible()

    for name, amount in (
        ("Operating profit", "SGD 1,955.00"),
        ("Net profit", "SGD 1,955.00"),
    ):
        expect(page.get_by_role("region", name=name, exact=True)).to_contain_text(amount)

    # What a let property changed by is profit; a home of one's own is other comprehensive income.
    page.goto("/assets")
    for name, let, was, now in (("Quay unit", True, "500", "600"), ("Harbour flat", False, "900", "950")):
        add_asset(page, "Property", name, was, "2026-02-28", let=let)
        revalue(page, name, "2026-03-31", now)
        page.goto("/assets")
    page.goto(f"/income-statement?{MARCH}")
    expect(total(page, "Fair value change")).to_contain_text("+SGD 100.00")
    expect(total(page, "Other comprehensive income")).to_contain_text("+SGD 50.00")
    expect(page.get_by_role("region", name="Net profit", exact=True)).to_contain_text("SGD 2,055.00")
    expect(total(page, "Exchange gain")).to_contain_text("SGD 0.00")
    page.get_by_role("region", name="Fair value change").get_by_role("link", name="Quay unit").click()
    expect(page).to_have_url(re.compile(r"/assets/item\?"))
    expect(page.get_by_role("heading", level=1)).to_have_text("Quay unit")

    # The balance sheet under its levels, and the cash flow by label.
    page.goto(f"/balance-sheet?{MARCH}")
    assets = page.get_by_role("region", name="Total assets")
    levels = ("Cash and cash equivalents", "Private assets")
    for level in levels:
        expect(assets.get_by_role("button", name=re.compile(f"^{level}"))).to_have_attribute("aria-expanded", "true")
    assert_no_sideways_scroll(page)
    page.goto(f"/cash-flow?{MARCH}")
    expect(page.get_by_role("region", name="By label").get_by_role("button").first).to_be_visible()
    assert_no_sideways_scroll(page)

    # The other standard names and orders the levels its own way.
    page.goto("/settings")
    preference(page, "Accounting standard")
    page.get_by_label("United States").click()  # it is marked once it is saved
    expect(page.get_by_label("United States")).to_be_checked()
    page.goto(f"/balance-sheet?{MARCH}")
    expect(assets.get_by_role("button", name=re.compile(f"^{levels[1]}"))).to_be_visible()

    # The classification page has the same levels, with the same members under them.
    page.goto("/classification")
    for name in ("Assets", "Private assets"):
        categories.get_by_role("button", name=name, exact=True).click()
    for thing in ("Quay unit", "Harbour flat"):
        expect(categories).to_contain_text(thing)
    assert_no_sideways_scroll(page)
