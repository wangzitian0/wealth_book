"""A Chinese page on a phone, as the books of two currencies read: what is to confirm is one line, the accounts that the
app makes have Chinese names, and the home page names money without a label as the cash flow page does. Every figure is
invented."""

from datetime import datetime

import pytest
from playwright.sync_api import expect
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    PHONE,
    assert_no_sideways_scroll,
    booked,
    drop,
    page,
    sign_up,
    web,
)
from test_to_confirm import LAYOUT, export

DAYS = ("2026-01-01", "2026-01-31")
FILES = {
    "everyday.csv": export(
        "Everyday account of", "111-222-333", *DAYS, "1000.00", "1365.00",
        "2026-01-05,PAY ACME,1000.00",
        "2026-01-09,QR 7F3K,-40.00",
        "2026-01-12,XK 4471,-90.00",
        "2026-01-14,YY DEPOSIT,25.00",
        "2026-01-20,MOVE AWAY,-30.00",
        "2026-01-30,TRANSFER TO SAVINGS,-500.00",
    ),
    "savings.csv": export(
        "Savings account of", "444-555-666", "2026-01-01", "2026-02-28", "200.00", "700.00",
        "2026-02-02,TRANSFER FROM EVERYDAY,500.00",
    ),
    "dollars.csv": export(
        "Dollar account of", "777-888-999", *DAYS, "500.00", "435.00",
        "2026-01-15,ZB TRADING,-60.00",
        "2026-01-16,QQ DEPOSIT,15.00",
        "2026-01-21,MOVE AWAY USD,-20.00",
    ),
}  # fmt: skip
TRANSFERS = ("TRANSFER TO SAVINGS", "TRANSFER FROM EVERYDAY", "MOVE AWAY", "MOVE AWAY USD")
SAID = {"PAY ACME": "SALARY"} | dict.fromkeys(TRANSFERS, "TRANSFER")
JANUARY = "start=2026-01-01&end=2026-01-31"


def judges(payers: list[dict]) -> list[dict]:
    """A model that knows the employer and the transfers, and says of the rest that no file names what it is."""
    return [{"index": of["index"], "category": SAID.get(of["text"], "TO_CONFIRM"), "why": "printed"} for of in payers]


@pytest.mark.uc("UC-40", "UC-50")
def test_a_chinese_page_says_each_thing_once_and_by_one_name(page, work, model, rates):  # noqa: F811
    model.judges = judges
    model.says("Dollar account of", LAYOUT | {"currency": "USD"})
    model.says("Everyday account of", LAYOUT)
    model.says("Savings account of", LAYOUT)
    rates.closes["USDSGD"] = "2"
    work(**model.settings, **rates.settings)
    page.clock.set_fixed_time(datetime(2026, 4, 15))
    page.set_viewport_size(PHONE)
    sign_up(page)
    drop(page, FILES)
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(len(FILES), timeout=120_000)
    day = {"start_date": "2026-01-01", "end_date": "2026-01-01"}
    model.turns = [[("get_income_statement", day)], "Nothing is there."]
    page.goto("/chat")
    question = page.get_by_role("textbox", name="Question")
    question.fill("What about New Year's Day?")
    expect(page.get_by_role("button", name="Ask", exact=True)).to_be_enabled()
    question.press("Enter")
    expect(page.get_by_role("list", name="Messages")).to_contain_text("Nothing is there.")
    # The reply is shown as it comes in. The list of conversations has it once it is kept.
    expect(page.get_by_label("Conversation", exact=True)).to_be_visible()
    page.context.add_cookies([{"name": "locale", "value": "zh", "url": page.url}])

    # A card stays in the chat: it says its year, and one day once.
    page.reload()
    answer = page.get_by_role("list", name="消息")
    expect(answer).to_contain_text("2026年1月1日")
    expect(answer).not_to_contain_text("1月1日 – ")

    # What is to confirm is one line on each side, whatever accounts and currencies it is of.
    page.goto(f"/income-statement?{JANUARY}")
    for side, amount in (("收入合计", "S$55.00"), ("支出合计", "S$250.00")):
        lines = page.get_by_role("region", name=side).get_by_role("link", name="待确认")
        expect(lines).to_have_count(1)
        expect(lines).to_contain_text(amount)
    assert_no_sideways_scroll(page)

    # The accounts that the app makes, also where two currencies tell them apart.
    for address in ("/portfolio?end=2026-01-31", f"/balance-sheet/group-other?{JANUARY}"):
        page.goto(address)
        main = page.get_by_role("main")
        expect(main).to_contain_text("账外的自有账户 (SGD)")
        expect(main).to_contain_text("账外的自有账户 (USD)")
        expect(main).not_to_contain_text("Own accounts outside these books")
    assert_no_sideways_scroll(page)

    # Money without a label has one name on the home page and on the cash flow page.
    for address in (f"/?{JANUARY}", f"/cash-flow?{JANUARY}"):
        page.goto(address)
        main = page.get_by_role("main")
        expect(main).to_contain_text("未打标签")
        expect(main).not_to_contain_text("未归类")
        assert_no_sideways_scroll(page)
