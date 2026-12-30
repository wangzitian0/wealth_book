"""The journal in a browser: a person types an entry, sees it beside what the files gave, and voids it."""

import pytest
from playwright.sync_api import expect
from test_screens import PHONE, assert_no_sideways_scroll, drop, page, sign_up, web  # noqa: F401
from test_to_confirm import JANUARY, a_model_of_these_files


@pytest.mark.uc("UC-26")
def test_a_person_types_an_entry_and_voids_it(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"january.csv": JANUARY})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Journal").click()
    expect(page.get_by_role("listitem", name="PAY ACME")).to_contain_text("SGD 1,000.00")
    form = page.get_by_role("form", name="New entry")
    form.get_by_label("Date").fill("2026-02-03")
    form.get_by_label("Memo").fill("Cash to a friend")
    form.get_by_label("Account of line 1").select_option(label="Expense - To Confirm (SGD)")
    form.get_by_label("Amount of line 1").fill("1,025")
    form.get_by_label("Account of line 2").select_option(label="2333 (SGD)")
    form.get_by_label("Amount of line 2").fill("1,024")
    form.get_by_role("button", name="Book entry").click()
    expect(form.get_by_role("alert")).to_contain_text("debits and credits")  # nothing is booked
    form.get_by_label("Amount of line 2").fill("1,025")
    # Offered for a line of what is had or owed, not of an expense.
    expect(form.get_by_label("Cash-flow type of line 1")).to_have_count(0)
    form.get_by_label("Cash-flow type of line 2").select_option(label="Money owed to you, collected or paid out")
    form.get_by_role("button", name="Book entry").click()

    entry = page.get_by_role("listitem", name="Cash to a friend")
    expect(entry).to_contain_text("Typed")
    expect(entry).to_contain_text("SGD 1,025.00")
    expect(entry).to_contain_text("Money owed to you, collected or paid out")
    expect(form.get_by_label("Memo")).to_have_value("")
    page.set_viewport_size(PHONE)
    assert_no_sideways_scroll(page)
    shown = page.get_by_role("group", name="Entries shown")
    shown.get_by_role("button", name="Typed").click()
    expect(page.get_by_role("listitem", name="PAY ACME")).to_have_count(0)

    entry.get_by_role("button", name="Void Cash to a friend").click()
    entry.get_by_label("Why Cash to a friend is voided").fill("Typed twice")
    entry.get_by_role("button", name="Void entry").click()
    expect(entry).to_have_count(0)
    shown.get_by_role("button", name="Voided").click()
    expect(entry).to_contain_text("Voided: Typed twice")

    # Kept as a draft, then posted.
    shown.get_by_role("button", name="All").click()
    form.get_by_label("Post immediately").uncheck()
    form.get_by_label("Date").fill("2026-02-04")
    form.get_by_label("Memo").fill("Not yet paid")
    form.get_by_label("Account of line 1").select_option(label="Expense - To Confirm (SGD)")
    form.get_by_label("Amount of line 1").fill("5")
    form.get_by_label("Account of line 2").select_option(label="2333 (SGD)")
    form.get_by_label("Amount of line 2").fill("5")
    form.get_by_role("button", name="Save draft").click()
    draft = page.get_by_role("listitem", name="Not yet paid")
    expect(draft).to_contain_text("Draft")
    draft.get_by_role("button", name="Post Not yet paid").click()
    expect(draft.get_by_role("button", name="Void Not yet paid")).to_be_visible()
