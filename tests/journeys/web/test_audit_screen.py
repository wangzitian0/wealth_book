"""The audit list and one transaction in a browser, on a phone: a person looks, puts right and takes back."""

import pytest
from playwright.sync_api import expect
from test_screens import (  # noqa: F401
    PHONE,
    assert_no_sideways_scroll,
    drop,
    from_menu,
    open_evidence,
    page,
    sign_up,
    web,
)
from test_to_confirm import JANUARY, a_model_of_these_files


@pytest.mark.uc("UC-52")
def test_a_person_audits_a_month_on_a_phone(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"january.csv": JANUARY})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)
    page.set_viewport_size(PHONE)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Audit").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Audit")
    expect(page.get_by_text("Reviewed 0/3")).to_be_visible()
    expect(page.get_by_role("link", name="XK 4471")).to_contain_text("-SGD 90.00")
    expect(page.get_by_role("link", name="PAY ACME")).to_contain_text("+SGD 1,000.00")
    assert_no_sideways_scroll(page)

    # By category, what nobody has said the use of stands under the name that the pages give it everywhere.
    page.get_by_role("button", name="Categories", exact=True).click()
    expect(page.get_by_role("region", name="To confirm", exact=True)).to_contain_text("XK 4471")
    page.get_by_role("button", name="Time", exact=True).click()

    page.get_by_role("link", name="XK 4471").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("XK 4471")
    subject = page.get_by_role("region", name="Category")
    expect(subject).to_contain_text("To confirm")
    subject.get_by_role("button", name="Change category").click()
    form = page.get_by_role("form", name="Change category")
    form.get_by_label("Category").select_option(label="Dining")
    form.get_by_role("button", name="Save").click()
    expect(subject).to_contain_text("Dining")
    assert_no_sideways_scroll(page)

    # The way back is where the change was made.
    subject.get_by_role("button", name="Undo").click()
    expect(subject).to_contain_text("To confirm")
    expect(subject.get_by_role("button", name="Undo")).to_have_count(0)

    open_evidence(page)
    rows = page.get_by_role("region", name="Rows")
    rows.get_by_role("button", name="Strike out").click()
    expect(subject).to_contain_text("All rows of this transaction are struck out")
    rows.get_by_role("button", name="Restore").click()
    expect(subject).to_contain_text("To confirm")

    # It has no category, so that is the button; it can be left so, from the menu.
    from_menu(page, "Leave it, and mark as looked at")
    expect(page.get_by_text("✓ Reviewed")).to_be_visible()
    assert_no_sideways_scroll(page)
    page.get_by_role("button", name="‹ Back").click()
    expect(page.get_by_text("Reviewed 1/3")).to_be_visible()


@pytest.mark.uc("UC-52")
def test_a_note_that_waits_is_said_to_be_the_line_on_a_phone(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"january.csv": JANUARY})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    def made(path: str, body: dict) -> dict:
        answered = page.request.post(f"/api{path}", data=body)
        assert answered.ok, answered.text()
        return answered.json()

    bank = next(of["id"] for of in page.request.get("/api/accounts").json()["items"] if of["file_ids"])
    pens = made("/accounts", {"name": "Stationery", "type": "expense", "currency": "SGD"})["id"]
    lines = [(pens, "debit"), (bank, "credit")]
    lines = [{"account_id": key, "direction": way, "amount": "41.00"} for key, way in lines]
    made("/journal-entries", {"day": "2026-01-10", "memo": "Pens", "lines": lines})
    page.set_viewport_size(PHONE)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Audit").click()
    # It waits: nobody has struck it out.
    noted = page.get_by_role("link", name="Pens")
    expect(noted).to_contain_text("Waiting for your answer")
    expect(noted).to_contain_text("Not counted")
    expect(noted).not_to_contain_text("Struck out")
    page.get_by_role("link", name="Pens").click()
    asked = page.get_by_role("region", name="Waiting for your answer")
    expect(asked).to_contain_text("Noted: -SGD 41.00")
    expect(asked).to_contain_text("QR 7F3K")
    assert_no_sideways_scroll(page)

    # The line that is asked about comes first; another one that the note may be is offered after it.
    asked.get_by_role("button", name="It is this line").first.click()
    expect(asked).to_have_count(0)
    expect(page.get_by_role("region", name="Category")).to_contain_text("SGD 40.00")
    open_evidence(page)
    expect(page.get_by_role("region", name="Rows")).to_contain_text("QR 7F3K")
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-52")
def test_a_person_adds_evidence_and_puts_two_movements_together_on_a_phone(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"january.csv": JANUARY})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)
    page.set_viewport_size(PHONE)
    page.goto("/transactions")
    page.get_by_role("link", name="XK 4471").click()
    open_evidence(page)
    rows = page.get_by_role("region", name="Rows")

    # What a receipt said is kept with the line, and counts no money.
    rows.get_by_role("button", name="Add evidence").click()
    form = page.get_by_role("form", name="Add evidence")
    form.get_by_label("Kind").select_option("receipt")
    form.get_by_label("Text").fill("Two chairs")
    form.get_by_label("Amount (optional)").fill("90")
    form.get_by_role("button", name="Save").click()
    added = page.get_by_role("region", name="Added evidence")
    for shown in ("Receipt", "Two chairs", "SGD 90.00", "counts no money"):
        expect(added).to_contain_text(shown)

    from_menu(page, "Merge")
    picker = page.get_by_role("dialog", name="Merge another transaction into this one")
    picker.get_by_label("Search").fill("QR")
    expect(picker.get_by_role("listitem")).to_have_count(1)
    picker.get_by_role("button", name="QR 7F3K").click()
    expect(picker).to_have_count(0)
    expect(rows.get_by_role("listitem")).to_have_count(2)
    assert_no_sideways_scroll(page)
    rows.get_by_role("listitem").filter(has_text="QR 7F3K").get_by_role("button", name="Move out").click()
    expect(rows.get_by_role("listitem")).to_have_count(1)
    here = page.url

    # Something is said of the one that came out: taking the step back would lose it, so the page asks first.
    page.goto("/transactions")
    page.get_by_role("link", name="QR 7F3K").click()
    subject = page.get_by_role("region", name="Category")
    subject.get_by_role("button", name="Change category").click()
    form = page.get_by_role("form", name="Change category")
    form.get_by_label("Category").select_option(label="Dining")
    form.get_by_role("button", name="Save").click()
    expect(subject).to_contain_text("Dining")
    page.goto(here)
    asked: list[str] = []
    page.once("dialog", lambda dialog: (asked.append(dialog.message), dialog.accept()))
    page.get_by_role("button", name="More actions").click()
    page.get_by_role("region", name="Changes").get_by_role("button", name="Undo").first.click()
    open_evidence(page)
    expect(rows.get_by_role("listitem")).to_have_count(2)
    assert asked[0].startswith("Changes made later depend on this step. Undo anyway?")
    assert_no_sideways_scroll(page)
