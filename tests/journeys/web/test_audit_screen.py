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

    page.get_by_role("navigation", name="Main").get_by_role("link", name="审计").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("审计")
    expect(page.get_by_text("已看 0/3")).to_be_visible()
    expect(page.get_by_role("link", name="XK 4471")).to_contain_text("-SGD 90.00")
    expect(page.get_by_role("link", name="PAY ACME")).to_contain_text("+SGD 1,000.00")
    assert_no_sideways_scroll(page)

    page.get_by_role("link", name="XK 4471").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("XK 4471")
    subject = page.get_by_role("region", name="科目")
    expect(subject).to_contain_text("待确认")
    subject.get_by_role("button", name="改科目").click()
    form = page.get_by_role("form", name="改科目")
    form.get_by_label("科目").select_option(label="餐饮")
    form.get_by_role("button", name="保存").click()
    expect(subject).to_contain_text("餐饮")
    assert_no_sideways_scroll(page)

    page.get_by_role("region", name="改动记录").get_by_role("button", name="撤销").click()
    expect(subject).to_contain_text("待确认")

    rows = page.get_by_role("region", name="明细")
    rows.get_by_role("button", name="废弃").click()
    expect(subject).to_contain_text("这笔的明细都废弃了")
    rows.get_by_role("button", name="恢复").click()
    expect(subject).to_contain_text("待确认")

    page.get_by_role("button", name="没问题").click()
    expect(page.get_by_text("✓ 已看")).to_be_visible()
    assert_no_sideways_scroll(page)
    page.get_by_role("button", name="‹ 返回").click()
    expect(page.get_by_text("已看 1/3")).to_be_visible()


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

    page.get_by_role("navigation", name="Main").get_by_role("link", name="审计").click()
    expect(page.get_by_role("link", name="Pens")).to_contain_text("未计入")
    page.get_by_role("link", name="Pens").click()
    asked = page.get_by_role("region", name="等你回答")
    expect(asked).to_contain_text("记的是 -SGD 41.00")
    expect(asked).to_contain_text("QR 7F3K")
    assert_no_sideways_scroll(page)

    asked.get_by_role("button", name="就是这笔").click()
    expect(asked).to_have_count(0)
    expect(page.get_by_role("region", name="科目")).to_contain_text("SGD 40.00")
    expect(page.get_by_role("region", name="明细")).to_contain_text("QR 7F3K")
    assert_no_sideways_scroll(page)
