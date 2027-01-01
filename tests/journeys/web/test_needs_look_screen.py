"""What wants a look, in a browser, at the width of a phone and of a laptop, in English and in Chinese: a transaction
says why and shows one button for it, each thing to do has one button, what the app did on its own is listed, and on a
wide screen the audit stands beside the transaction. The files are invented."""

import pytest
from playwright.sync_api import expect
from test_screens import (  # noqa: F401
    PHONE,
    assert_no_sideways_scroll,
    booked,
    drop,
    from_menu,
    open_history,
    page,
    preference,
    sign_up,
    web,
)
from test_to_confirm import a_model_of_these_files, export

LAPTOP = {"width": 1440, "height": 900}
EVERYDAY = ("Everyday account of", "111-222-333")
FILES = {
    "january.csv": export(
        *EVERYDAY, "2026-01-01", "2026-01-31", "1000.00", "1570.00",
        "2026-01-05,PAY ACME,1000.00",
        "2026-01-09,TO SAVINGS,-300.00",
        "2026-01-10,QR 7F3K,-40.00",
        "2026-01-12,XK 4471,-90.00",
    ),
    # The first week of the same account again, as a second export of it: its one line is the same money.
    "first-week.csv": export(*EVERYDAY, "2026-01-01", "2026-01-06", "1000.00", "2000.00",
                             "2026-01-05,PAY ACME,1000.00"),
    "jar.csv": export("Everyday account of", "777-888-999", "2026-01-01", "2026-01-31", "0.00", "300.00",
                      "2026-01-09,FROM EVERYDAY,300.00"),
}  # fmt: skip


def a_month_with_something_to_look_at(page, work, model, rates) -> None:  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, FILES)
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(len(FILES), timeout=180_000)

    def made(path: str, body: dict) -> dict:
        answered = page.request.post(f"/api{path}", data=body)
        assert answered.ok, answered.text()
        return answered.json()

    bank = next(of["id"] for of in page.request.get("/api/accounts").json()["items"] if of["file_ids"])
    pens = made("/accounts", {"name": "Stationery", "type": "expense", "currency": "SGD"})["id"]
    lines = [
        {"account_id": key, "direction": way, "amount": "41.00"} for key, way in [(pens, "debit"), (bank, "credit")]
    ]
    made("/journal-entries", {"day": "2026-01-10", "memo": "Pens", "lines": lines})


def one_button_each(things) -> None:
    for at in range(things.count()):
        thing = things.nth(at)
        expect(thing.locator("button:visible, a[class*='btn-']:visible"), thing.inner_text()).to_have_count(1)


@pytest.mark.uc("UC-17", "UC-52")
def test_what_wants_a_look_says_why_and_has_one_button_on_a_phone(page, work, model, rates):  # noqa: F811
    a_month_with_something_to_look_at(page, work, model, rates)
    page.set_viewport_size(PHONE)

    # Each thing to do has one button. It opens the answers, which are not shown before.
    page.goto("/todo")
    things = page.get_by_role("list", name="To do").locator(":scope > li")
    note = things.filter(has_text="Pens")
    expect(note).to_be_visible()
    one_button_each(things)
    note.get_by_role("button", name="Answer").click()
    # Each line that the note may be can be answered with: the one that is asked about, then the others.
    expect(note.get_by_role("button", name="It is this line")).to_have_count(3)
    # The payers that nobody could sort are one card with one button, and are sorted out of the tree.
    to_sort = page.get_by_role("region", name="Payers to sort")
    expect(to_sort).to_contain_text("XK 4471")
    expect(to_sort).to_contain_text("QR 7F3K")
    expect(to_sort.locator("a[class*='btn-']")).to_have_count(1)
    expect(page.get_by_role("combobox")).to_have_count(0)
    assert_no_sideways_scroll(page)

    # What the app did on its own stands with the files, each leading to its transaction.
    page.goto("/files")
    notices = page.get_by_role("region", name="Notices: done by the app, for a look")
    notices.get_by_text("Notices: done by the app").click()  # folded until asked for
    matched = notices.get_by_role("link", name="Matched as a transfer")
    expect(matched).to_contain_text("SGD 300.00")
    expect(matched).to_contain_text("neither income nor spending")
    twice = notices.get_by_role("link", name="Listed twice, counted once: PAY ACME SGD 1,000.00")
    twice.click()

    # The model's word, listed twice: one button, the records, and the history folded.
    expect(page.get_by_role("heading", level=1)).to_have_text("PAY ACME")
    # The model's word alone is quiet: the note here is of the second record.
    expect(page.get_by_role("note")).to_have_text("The same money is recorded twice here. It is counted once.")
    expect(page.get_by_text("The model: “printed”")).to_be_visible()
    expect(page.locator("button.btn-primary:visible")).to_have_text(["Looks right"])
    rows = page.get_by_role("region", name="Original records")
    expect(rows.get_by_role("listitem")).to_have_count(2)  # in sight without a tap
    expect(rows).to_contain_text("Duplicate")
    expect(page.get_by_role("region", name="Changes")).to_have_count(0)
    assert_no_sideways_scroll(page)
    page.get_by_role("button", name="Looks right").click()
    expect(page.get_by_text("✓ Reviewed")).to_be_visible()
    expect(page.locator("button.btn-primary:visible")).to_have_count(0)
    page.get_by_role("button", name="‹ Back").click()
    # Looked at, it is no news any more.
    notices.get_by_text("Notices: done by the app").click()
    expect(matched).to_be_visible()
    expect(twice).to_have_count(0)

    # No category: that is the one button. The history, with its way back, is folded at the end.
    page.goto("/transactions")
    page.get_by_role("link", name="XK 4471").click()
    expect(page.get_by_role("note")).to_have_text("It has no category yet, so it is booked as To confirm.")
    expect(page.locator("button.btn-primary:visible")).to_have_text(["Choose a category"])
    page.get_by_role("button", name="Choose a category").click()
    form = page.get_by_role("form", name="Change category")
    form.get_by_role("button", name="Dining", exact=True).click()
    form.get_by_role("button", name="Save").click()
    subject = page.get_by_role("region", name="Category")
    expect(subject).to_contain_text("Dining")
    expect(page.locator("button.btn-primary:visible")).to_have_text(["Looks right"])
    page.get_by_role("button", name="More actions").click()
    menu = page.get_by_role("dialog", name="More actions")
    expect(menu.get_by_role("button", name="Split")).to_be_visible()
    menu.get_by_role("button", name="Close").click()
    open_history(page)
    page.get_by_role("region", name="Changes").get_by_role("button", name="Undo").click()
    expect(subject).to_contain_text("To confirm")
    assert_no_sideways_scroll(page)

    # A note that waits: the question and its answers come first, and there is no other main button.
    page.goto("/transactions")
    page.get_by_role("link", name="Pens").click()
    expect(page.get_by_role("region", name="Waiting for your answer")).to_contain_text("Noted: -SGD 41.00")
    expect(page.locator("button.btn-primary:visible")).to_have_text(["It is this line"])


@pytest.mark.uc("UC-52")
def test_the_audit_stands_beside_the_transaction_on_a_laptop(page, work, model, rates):  # noqa: F811
    a_month_with_something_to_look_at(page, work, model, rates)
    page.set_viewport_size(LAPTOP)

    page.goto("/transactions")
    audit = page.get_by_role("heading", name="Audit", level=1)
    expect(audit).to_be_visible()
    # The first of the list is open beside it, with its button, before anything is pressed.
    first = page.locator('a[aria-current="true"]')
    expect(first).to_have_count(1)
    expect(page.get_by_role("region", name="Category")).to_be_visible()
    expect(page.get_by_role("button", name="‹ Back")).to_have_count(0)

    other = page.get_by_role("link", name="XK 4471")
    other.click()
    expect(page.get_by_role("heading", level=1)).to_have_text("XK 4471")
    expect(page.get_by_role("heading", name="Audit", level=2)).to_be_visible()
    expect(other).to_have_attribute("aria-current", "true")
    listed, open_one = other.bounding_box(), page.get_by_role("region", name="Category").bounding_box()
    assert listed["x"] + listed["width"] <= open_one["x"], (listed, open_one)
    assert_no_sideways_scroll(page)

    # What is chosen to be listed stays, also when another one is opened.
    page.get_by_role("button", name="Status").click()
    page.get_by_role("dialog", name="Status").get_by_role("button", name="Needs a look").click()
    expect(page).to_have_url("/transactions?show=look")
    expect(page.get_by_role("link", name="PAY ACME")).to_have_count(0)  # the model's word asks for nothing
    page.get_by_role("link", name="QR 7F3K").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("QR 7F3K")
    expect(page.get_by_role("button", name="Needs a look ▾")).to_be_visible()
    from_menu(page, "Leave it, and mark as looked at")
    expect(page.get_by_text("✓ Reviewed", exact=True).first).to_be_visible()

    # Narrow again, it is one page at a time.
    page.set_viewport_size(PHONE)
    expect(page.get_by_role("heading", name="Audit")).to_have_count(0)
    expect(page.get_by_role("button", name="‹ Back")).to_be_visible()


@pytest.mark.uc("UC-52")
@pytest.mark.parametrize("screen", [PHONE, LAPTOP], ids=["phone", "laptop"])
def test_the_same_in_chinese(page, work, model, rates, screen):  # noqa: F811
    a_month_with_something_to_look_at(page, work, model, rates)
    page.goto("/settings")
    preference(page, "Language")
    page.get_by_role("button", name="中文").click()
    expect(page.locator("html")).to_have_attribute("lang", "zh-CN")
    page.set_viewport_size(screen)

    page.goto("/todo")
    things = page.get_by_role("list", name="要你处理").locator(":scope > li")
    expect(page.get_by_role("region", name="要归类的收付款方").get_by_role("link", name="去标")).to_be_visible()
    expect(things.filter(has_text="Pens").get_by_role("button", name="回答")).to_be_visible()
    one_button_each(things)
    page.goto("/files")
    notices = page.get_by_role("region", name="通知 · 系统自己做的，看一眼就好")
    notices.get_by_text("系统自己做的").click()
    expect(notices.get_by_role("link", name="自动配对")).to_contain_text("不算收支")
    assert_no_sideways_scroll(page)

    notices.get_by_role("link", name="重复没有计：PAY ACME").click()
    expect(page.get_by_role("note")).to_have_text("同一笔钱在这里记了两次，只算一次。")
    # The model wrote its reason in English: a Chinese page leaves it out.
    expect(page.get_by_text("模型说")).to_have_count(0)
    expect(page.get_by_text("原始记录（2）")).to_be_visible()
    expect(page.locator("button.btn-primary:visible")).to_have_text(["没问题"])
    page.get_by_role("button", name="更多操作").click()
    expect(page.get_by_role("dialog", name="更多操作")).to_be_visible()
    assert_no_sideways_scroll(page)
