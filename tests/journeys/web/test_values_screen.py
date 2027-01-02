"""Typed values in a browser: a person says what a flat, a loan and a grant are worth, and reads the balance sheet."""

import hashlib
import re

import pytest
from playwright.sync_api import Page, expect
from test_screens import (  # noqa: F401 (the fixtures of the journeys)
    PHONE,
    assert_fields_stand_apart,
    assert_no_sideways_scroll,
    go,
    page,
    sign_up,
    web,
)


def open_add(screen: Page):
    screen.get_by_role("main").get_by_role("button", name="＋ Add an asset").click()
    return screen.get_by_role("dialog")


def close_added(screen: Page) -> None:
    sheet = screen.get_by_role("dialog")
    expect(sheet.get_by_role("status")).to_contain_text("Added.")
    screen.keyboard.press("Escape")
    expect(sheet).to_have_count(0)


def add_asset(screen: Page, kind: str, name: str, price: str, day: str, *, let: bool = False) -> None:
    """A thing that was had already, on the assets page."""
    sheet = open_add(screen)
    sheet.get_by_role("group", name="Kind").get_by_role("button", name=kind, exact=True).click()
    form = sheet.get_by_role("form", name="Add an asset")
    form.get_by_label("Name").fill(name)
    # A home or a thing is asked what it is worth now; what has a market, the price of one.
    form.get_by_label("Value now" if kind in ("Property", "Car", "Something else") else "Price of one").fill(price)
    form.get_by_label("Date").fill(day)
    if let:
        form.get_by_text("More details").click()
        form.get_by_role("button", name="Let out").click()
    form.get_by_role("button", name="Add", exact=True).click()
    close_added(screen)


def fill_value(form, day: str, value: str) -> None:
    form.get_by_label("Worth on").fill(day)
    form.get_by_role("textbox", name=re.compile("Value or amount owed|Amount owed")).fill(value)
    form.get_by_role("button", name="Save value").click()


def type_value(screen: Page, kind: str, name: str, day: str, value: str) -> None:
    """A thing of a kind that only typed values speak of, on the assets page."""
    sheet = open_add(screen)
    sheet.get_by_role("button", name="＋ Other kinds").click()
    sheet.get_by_role("group", name="Other kinds").get_by_role("button", name=kind, exact=True).click()
    form = sheet.get_by_role("form", name="Add a value")
    form.get_by_label("Name").fill(name)
    fill_value(form, day, value)
    close_added(screen)
    expect(screen.get_by_role("main").get_by_role("link", name=re.compile(name))).to_be_visible()


def revalue(screen: Page, name: str, day: str, value: str) -> None:
    """What a thing is worth on a day, typed on its page."""
    screen.get_by_role("main").get_by_role("link", name=re.compile(name)).click()
    screen.get_by_role("button", name="＋ Record a value").click()
    sheet = screen.get_by_role("dialog")
    fill_value(sheet.get_by_role("form", name="Add a value"), day, value)
    expect(sheet).to_have_count(0)


@pytest.mark.uc("UC-36", "UC-37")
def test_typed_values_are_in_the_balance_sheet_with_the_restricted_part_told_apart(page):  # noqa: F811
    sign_up(page)
    go(page, "Other assets")
    add_asset(page, "Property", "Harbour flat", "500,000", "2026-01-15")
    revalue(page, "Harbour flat", "2026-01-15", "500,000")  # an amount may be grouped in threes
    records = page.get_by_role("region", name="Records").get_by_role("listitem")
    expect(records).to_have_count(2)
    page.get_by_role("link", name="All assets").click()
    type_value(page, "Mortgage balance", "Flat loan", "2026-01-15", "300000")
    type_value(page, "Restricted stock units", "Orchard grant", "2026-02-01", "42000")
    add_asset(page, "Something else", "Coin collection", "3000", "2026-02-01")
    # What the things are worth tells their lines from those of the menu that a wide screen has beside them.
    listed = page.get_by_role("main").get_by_role("listitem").filter(has_text="SGD")
    expect(listed).to_have_count(4)
    # The form fits a phone.
    wide = page.viewport_size
    page.set_viewport_size(PHONE)
    sheet = open_add(page)
    assert_fields_stand_apart(sheet.get_by_role("form", name="Add an asset"))
    assert_no_sideways_scroll(page)
    page.keyboard.press("Escape")
    page.set_viewport_size(wide)

    page.goto("/balance-sheet")
    assets = page.get_by_role("region", name="Total assets")
    expect(assets).to_contain_text("Harbour flat")
    expect(assets).to_contain_text("Orchard grant (Restricted stock units)")
    said = (
        "Of the assets, SGD 545,000.00 is restricted or illiquid. "  # a thing of one's own is not at hand either
        "Net worth without it, and without what is owed on it: SGD 0.00."
    )
    expect(page.get_by_text(said)).to_be_visible()
    expect(page.get_by_text("✓ Assets")).to_be_visible()
    assert_no_sideways_scroll(page)

    page.goto("/assets")
    # A value is deleted on the page of its thing, and only when the person confirms it.
    page.get_by_role("main").get_by_role("link", name=re.compile("Orchard grant")).click()
    delete = page.get_by_role("button", name="Delete Orchard grant of Feb 1, 2026")
    asked: list[str] = []
    page.once("dialog", lambda dialog: (asked.append(dialog.message), dialog.dismiss()))
    delete.click()
    assert asked == ["Delete Orchard grant of Feb 1, 2026? It leaves your books and reports."]
    expect(records).to_have_count(1)
    page.once("dialog", lambda dialog: dialog.accept())
    delete.click()
    # With its last value the thing is gone, and the list is shown.
    expect(page).to_have_url(re.compile("/assets$"))
    expect(listed).to_have_count(3)


@pytest.mark.uc("UC-36")
def test_a_person_gives_the_evidence_of_a_value(page):  # noqa: F811
    sign_up(page)
    go(page, "Other assets")
    add_asset(page, "Property", "Harbour flat", "500000", "2026-01-15")
    page.get_by_role("main").get_by_role("link", name=re.compile("Harbour flat")).click()
    page.get_by_role("button", name="＋ Record a value").click()
    form = page.get_by_role("dialog").get_by_role("form", name="Add a value")
    form.get_by_text("Evidence and where it is from").click()
    form.get_by_label("Source", exact=True).fill("Harbour Valuers")
    document = {"name": "appraisal.pdf", "mimeType": "application/pdf", "buffer": b"invented appraisal"}
    form.get_by_label("Document (only").set_input_files(document)
    digest = hashlib.sha256(b"invented appraisal").hexdigest()
    expect(form).to_contain_text(f"SHA-256: {digest}")
    fill_value(form, "2026-01-15", "500000")
    listed = page.get_by_role("region", name="Records").get_by_role("listitem").filter(has_text="Harbour Valuers")
    expect(listed).to_contain_text("from Harbour Valuers (appraisal.pdf)")
    expect(listed).to_contain_text(digest)
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-36")
def test_the_dialog_says_it_added_without_waiting_for_the_lists(page):  # noqa: F811
    sign_up(page)
    go(page, "Other assets")
    expect(page.get_by_role("main").get_by_role("button", name="＋ Add an asset")).to_be_visible()
    held = []
    # The lists that are read again do not come: what was saved is said all the same.
    page.route("**/api/assets", lambda route: held.append(route) if route.request.method == "GET" else route.fallback())
    add_asset(page, "Property", "Harbour flat", "500000", "2026-01-15")
    assert held, "the list was not held"
    held[-1].fallback()
    expect(page.get_by_role("main").get_by_role("link", name=re.compile("Harbour flat"))).to_be_visible()


@pytest.mark.uc("UC-36")
def test_a_value_typed_before_the_list_has_come_is_in_it(page):  # noqa: F811
    held = []

    def first_list(route):
        if held or route.request.method != "GET":
            route.fallback()
        else:
            held.append(route)  # the list that was asked before the value: it does not come in time

    # Before the sign-in: the menu beside the first page already asks for the list, to say how much it holds.
    page.route("**/api/assets", first_list)
    sign_up(page)
    go(page, "Other assets")
    type_value(page, "Mortgage balance", "Flat loan", "2026-03-15", "300000")
    assert held, "the list was not held"
