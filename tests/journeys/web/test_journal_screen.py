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
    form.get_by_role("button", name="Book entry").click()

    entry = page.get_by_role("listitem", name="Cash to a friend")
    expect(entry).to_contain_text("Typed")
    expect(page.get_by_role("listitem", name="PAY ACME")).to_have_count(0)  # what files say is under Audit
    expect(entry).to_contain_text("SGD 1,025.00")
    expect(form.get_by_label("Memo")).to_have_value("")
    page.set_viewport_size(PHONE)
    assert_no_sideways_scroll(page)
    shown = page.get_by_role("group", name="Entries shown")

    entry.get_by_role("button", name="Strike out Cash to a friend").click()
    entry.get_by_label("Why Cash to a friend is struck out").fill("Typed twice")
    entry.get_by_role("button", name="Strike out entry").click()
    expect(entry).to_have_count(0)
    shown.get_by_role("button", name="Struck out").click()
    expect(entry).to_contain_text("Struck out: Typed twice")

    # Kept as a draft, then posted.
    shown.get_by_role("button", name="Typed").click()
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
    expect(draft.get_by_role("button", name="Strike out Not yet paid")).to_be_visible()

    # What a person knows the month of alone, and what an account changed by in a month that no statement says.
    form.get_by_label("Post immediately").check()
    form.get_by_label("Month only").check()
    form.get_by_label("Date").fill("2026-02")
    form.get_by_label("Memo").fill("Lunches in the month")
    form.get_by_label("Account of line 1").select_option(label="Expense - To Confirm (SGD)")
    form.get_by_label("Amount of line 1").fill("80")
    form.get_by_label("Account of line 2").select_option(label="2333 (SGD)")
    form.get_by_label("Amount of line 2").fill("80")
    form.get_by_role("button", name="Book entry").click()
    expect(page.get_by_role("listitem", name="Lunches in the month")).to_contain_text("Feb 2026")

    totals = page.get_by_role("region", name="Note a total")
    totals.get_by_label("Account").select_option(label="2333 (SGD)")
    totals.get_by_label("From").fill("2026-02")
    totals.get_by_label("Change (negative if it fell)").fill("-2,000")
    totals.get_by_role("button", name="Save total").click()
    noted = totals.get_by_role("list", name="Noted totals")
    # The lunches and the payment that was posted above are part of it: 2000 less 80 and 5 is unexplained.
    expect(noted).to_contain_text("Feb 2026Unexplained: -SGD 1,915.00")
    expect(noted).to_contain_text("-SGD 2,000.00")
    assert_no_sideways_scroll(page)

    page.goto("/cash-flow?start=2026-02-01&end=2026-02-28")
    expect(page.get_by_role("region", name="Cash", exact=True)).to_contain_text(
        "of which unexplained · 2333-SGD 1,915.00"
    )
    page.goto("/journal")
    noted.get_by_role("button", name="Delete").click()
    expect(noted).to_have_count(0)
