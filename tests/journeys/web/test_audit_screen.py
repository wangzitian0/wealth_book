"""The audit list and one transaction in a browser, on a phone: a person looks, puts right and takes back."""

import pytest
from playwright.sync_api import expect
from test_screens import PHONE, assert_no_sideways_scroll, drop, page, sign_up, web  # noqa: F401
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

    page.get_by_role("region", name="Changes").get_by_role("button", name="Undo").click()
    expect(subject).to_contain_text("To confirm")

    rows = page.get_by_role("region", name="Rows")
    rows.get_by_role("button", name="Strike out").click()
    expect(subject).to_contain_text("All rows of this transaction are struck out")
    rows.get_by_role("button", name="Restore").click()
    expect(subject).to_contain_text("To confirm")

    page.get_by_role("button", name="Looks right").click()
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
    expect(page.get_by_role("link", name="Pens")).to_contain_text("Not counted")
    page.get_by_role("link", name="Pens").click()
    asked = page.get_by_role("region", name="Waiting for your answer")
    expect(asked).to_contain_text("Noted: -SGD 41.00")
    expect(asked).to_contain_text("QR 7F3K")
    assert_no_sideways_scroll(page)

    asked.get_by_role("button", name="It is this line").click()
    expect(asked).to_have_count(0)
    expect(page.get_by_role("region", name="Category")).to_contain_text("SGD 40.00")
    expect(page.get_by_role("region", name="Rows")).to_contain_text("QR 7F3K")
    assert_no_sideways_scroll(page)
