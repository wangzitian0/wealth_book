"""Typed values in a browser: a person says what a flat, a loan and a grant are worth, and reads the balance sheet."""

import hashlib

import pytest
from playwright.sync_api import Page, expect
from test_screens import (  # noqa: F401 (the fixtures of the journeys)
    PHONE,
    assert_fields_stand_apart,
    assert_no_sideways_scroll,
    page,
    sign_up,
    web,
)


def type_value(screen: Page, kind: str, name: str, day: str, value: str, currency: str | None = "sgd") -> None:
    form = screen.get_by_role("form", name="Add a value")
    form.get_by_label("Kind").select_option(label=kind)
    form.get_by_label("Name").fill(name)
    form.get_by_label("Worth on").fill(day)
    form.get_by_role("textbox", name="Value or amount owed").fill(value)
    if currency:
        form.get_by_label("Currency").fill(currency)
    form.get_by_role("button", name="Save value").click()
    expect(screen.get_by_role("region", name="Typed values").get_by_text(name, exact=True)).to_be_visible()


@pytest.mark.uc("UC-36", "UC-37")
def test_typed_values_are_in_the_balance_sheet_with_the_restricted_part_told_apart(page):  # noqa: F811
    sign_up(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Other assets").click()
    # What the box of the currency shows is in it: the currency of the reports. An amount may be grouped in threes.
    expect(page.get_by_label("Currency")).to_have_value("SGD")
    type_value(page, "Property", "Harbour flat", "2026-01-15", "500,000", currency=None)
    type_value(page, "Mortgage balance (owed)", "Flat loan", "2026-01-15", "300000")
    type_value(page, "Restricted stock units (restricted)", "Orchard grant", "2026-02-01", "42000")
    type_value(page, "Other asset", "Coin collection", "2026-02-01", "3000")
    listed = page.get_by_role("region", name="Typed values").get_by_role("listitem")
    expect(listed).to_have_count(4)
    # The form fits a phone.
    wide = page.viewport_size
    page.set_viewport_size(PHONE)
    assert_fields_stand_apart(page.get_by_role("form", name="Add a value"))
    assert_no_sideways_scroll(page)
    page.set_viewport_size(wide)

    page.goto("/balance-sheet")
    assets = page.get_by_role("region", name="Total assets")
    expect(assets).to_contain_text("Harbour flat (Property)")
    expect(assets).to_contain_text("Orchard grant (Restricted stock units)")
    said = (
        "Of the assets, SGD 542,000.00 is restricted or illiquid. "
        "Net worth without it, and without what is owed on it: SGD 3,000.00."
    )
    expect(page.get_by_text(said)).to_be_visible()
    expect(page.get_by_text("✓ Assets")).to_be_visible()

    assets.get_by_role("button", name="Harbour flat (Property)").click()
    expect(page.get_by_role("dialog")).to_contain_text("Harbour flat, typed")
    page.get_by_role("dialog").get_by_role("button", name="Close").click()
    assert_no_sideways_scroll(page)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Other assets").click()
    # A value is deleted on the page of its thing, and only when the person confirms it.
    listed.get_by_role("link", name="Orchard grant").click()
    records = page.get_by_role("list", name="Typed values").get_by_role("listitem")
    delete = page.get_by_role("button", name="Delete Orchard grant of Feb 1, 2026")
    asked: list[str] = []
    page.once("dialog", lambda dialog: (asked.append(dialog.message), dialog.dismiss()))
    delete.click()
    assert asked == ["Delete Orchard grant of Feb 1, 2026? It leaves your books and reports."]
    expect(records).to_have_count(1)
    page.once("dialog", lambda dialog: dialog.accept())
    delete.click()
    expect(records).to_have_count(0)
    page.get_by_role("link", name="All assets").click()
    expect(listed).to_have_count(3)


@pytest.mark.uc("UC-36")
def test_a_person_gives_the_evidence_of_a_value(page):  # noqa: F811
    sign_up(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Other assets").click()
    form = page.get_by_role("form", name="Add a value")
    form.get_by_label("Source", exact=True).fill("Harbour Valuers")
    document = {"name": "appraisal.pdf", "mimeType": "application/pdf", "buffer": b"invented appraisal"}
    form.get_by_label("Document (only").set_input_files(document)
    digest = hashlib.sha256(b"invented appraisal").hexdigest()
    expect(form).to_contain_text(f"SHA-256: {digest}")
    type_value(page, "Property", "Harbour flat", "2026-01-15", "500000")
    page.get_by_role("region", name="Typed values").get_by_role("link", name="Harbour flat").click()
    listed = page.get_by_role("list", name="Typed values").get_by_role("listitem")
    expect(listed).to_contain_text("from Harbour Valuers (appraisal.pdf)")
    expect(listed).to_contain_text(digest)
    assert_no_sideways_scroll(page)
