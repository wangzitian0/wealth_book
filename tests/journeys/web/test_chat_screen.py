"""The chat in a browser: a person asks, reads the answer, finds the conversation again and ends it."""

from datetime import datetime

import pytest
from conftest import Breaks
from playwright.sync_api import expect
from test_screens import (  # noqa: F401 (fixtures)
    PHONE,
    assert_no_sideways_scroll,
    bell,
    booked,
    drop,
    page,
    sign_up,
    web,
)
from test_to_confirm import FILES, a_model_of_these_files


@pytest.mark.uc("UC-50")
def test_a_person_asks_about_their_money(page, model):  # noqa: F811
    model.turns = [
        [("search_transactions", {"direction": "out"}), ("get_balance_sheet", {"as_of_date": "2026-03-31"})],
        "Nothing is in your books yet.",
        "**Upload** a statement first.\n\n| What | How |\n| --- | --- |\n| Bank | CSV |\n\n- one\n- two\n\n```text\nSGD 1.00 | ---\n**as written**\n```\n\n<img src=x>",
    ]
    page.set_viewport_size(PHONE)
    sign_up(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Chat").click()
    # Under where the question is written, the page says that it goes to a model. Read once, the notice stays away.
    notice = page.get_by_role("region", name="Disclaimer")
    expect(notice).to_contain_text("is sent to the AI model provider")
    assert_no_sideways_scroll(page)
    notice.get_by_role("button", name="I understand").click()
    expect(notice).to_have_count(0)
    messages = page.get_by_role("list", name="Messages")
    question, ask = page.get_by_role("textbox", name="Question"), page.get_by_role("button", name="Ask", exact=True)
    expect(ask).to_be_disabled()  # there is nothing to ask yet
    brief = page.get_by_role("region", name="Advisor brief")
    expect(brief).to_contain_text("Nothing needs your attention right now.")
    ask_ai = brief.get_by_role("button", name="Ask AI")
    expect(ask_ai).to_be_hidden()  # the brief is folded
    brief.get_by_text("Advisor brief").click()
    page.get_by_role("button", name="Any unusual spending trends?").click()  # a suggested question is sent
    answer = messages.get_by_role("listitem", name="Assistant")
    expect(answer.locator("p")).to_contain_text(
        ["Nothing is in your books yet.", "The above analysis is for reference only."]
    )
    expect(messages.get_by_role("listitem", name="You")).to_have_text("Any unusual spending trends?")
    expect(question).to_have_value("")

    # Under the answer: the pages that show what it was made from.
    behind = answer.get_by_role("navigation", name="Behind this answer")
    expect(behind.get_by_role("link")).to_have_text(["Balance sheet, Mar 31, 2026", "Audit"])
    behind.get_by_role("link", name="Balance sheet, Mar 31, 2026").click()
    expect(page).to_have_url("/balance-sheet?start=2026-03-01&end=2026-03-31")
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Chat").click()
    expect(page).to_have_url("/chat")

    # The conversation is there after a reload, and goes on.
    page.reload()
    expect(page.get_by_label("Conversation")).to_contain_text("Any unusual spending trends?")
    expect(notice).to_have_count(0)
    expect(answer).to_have_count(1)
    question.fill("What now?")
    ask.click()
    expect(answer).to_have_count(2)
    expect(answer.nth(1)).to_contain_text("Upload a statement first.")
    # What the model marks is shown so, and what it writes as HTML stays words.
    second = answer.nth(1)
    expect(second.locator("strong")).to_have_text("Upload")
    expect(second.get_by_role("columnheader")).to_have_text(["What", "How"])
    expect(second.get_by_role("cell")).to_have_text(["Bank", "CSV"])
    expect(second.locator("ul > li")).to_have_text(["one", "two"])
    # A block of code stands as it was written, without its fences.
    expect(second.locator("pre")).to_have_text("SGD 1.00 | ---\n**as written**", use_inner_text=True)
    expect(second).not_to_contain_text("`")
    expect(second).to_contain_text("<img src=x>")
    expect(second.locator("img")).to_have_count(0)
    assert [of["role"] for of in model.chats[-1]["messages"]] == ["system", "user", "assistant", "user"]
    assert_no_sideways_scroll(page)

    page.get_by_label("Conversation").select_option(label="New conversation")
    expect(messages).to_have_count(0)
    page.get_by_label("Conversation").select_option(label="Any unusual spending trends?")
    expect(answer).to_have_count(2)
    # A conversation is deleted only when the person confirms it.
    asked: list[str] = []
    page.once("dialog", lambda dialog: (asked.append(dialog.message), dialog.dismiss()))
    page.get_by_role("button", name="Delete").click()
    assert asked == ["Delete this conversation? Its questions and answers are gone."]
    expect(answer).to_have_count(2)
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Delete").click()
    expect(page.get_by_label("Conversation")).to_have_count(0)
    expect(messages).to_have_count(0)

    # "Ask AI" of the brief sends its question as it is tapped; what is being written in the box stays there.
    question.fill("Half a thought")
    model.turns = ["Nothing needs you."]
    brief.get_by_text("Advisor brief").click()
    ask_ai.click()
    expect(answer).to_contain_text("Nothing needs you.")
    expect(messages.get_by_role("listitem", name="You")).to_have_text(
        "What needs my attention now, and what is the safest next step?"
    )
    expect(question).to_have_value("Half a thought")


@pytest.mark.uc("UC-17")
def test_a_person_asks_about_an_item_and_keeps_the_question_when_no_answer_comes(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    rates.closes["USDSGD"] = "2"
    work(**model.settings, **rates.settings)
    page.set_viewport_size(PHONE)
    page.clock.set_fixed_time(datetime(2026, 4, 15))  # a fixed today, in the year of the files
    sign_up(page)
    drop(page, FILES)
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(len(FILES), timeout=120_000)
    bell(page).click()
    assert_no_sideways_scroll(page)

    # An item is asked about on its page: the chat opens and sends the question.
    page.get_by_role("region", name="Payers to sort").get_by_role("link", name="Say what they were").click()
    page.get_by_text("All payers", exact=False).click()
    point = page.get_by_role("list", name="All payers", exact=True).locator(":scope > li").filter(has_text="XK 4471")
    # The list from before the last file was booked is shown while the new one is asked: wait for both payments.
    expect(point).to_contain_text("115.00")
    # The reply breaks off: the question is back in the box, to be sent again.
    model.turns = [Breaks("These payments "), "These are two payments to XK 4471."]
    point.get_by_role("button", name="Ask about XK 4471", exact=True).click()
    expect(page).to_have_url("/chat")
    question, ask = page.get_by_role("textbox", name="Question"), page.get_by_role("button", name="Ask", exact=True)
    # A page writes a no-break space between a currency and its amount.
    asked = (
        'What is the SGD\xa0115.00 paid to "XK 4471"? '
        "Paid 2 times. No file says what it was for. Which category fits it?"
    )
    expect(page.get_by_role("alert").filter(has_text="ask it again")).to_be_visible()
    expect(question).to_have_value(asked)
    messages = page.get_by_role("list", name="Messages")
    expect(messages).to_have_count(0)
    ask.click()
    expect(messages.get_by_role("listitem", name="Assistant")).to_contain_text("two payments to XK 4471")
    expect(question).to_have_value("")
    # A reload does not send it a second time.
    page.reload()
    expect(messages).to_have_count(1)
    expect(messages.get_by_role("listitem", name="You")).to_have_count(1)
    expect(question).to_have_value("")
    assert len(model.chats) == 2

    # One payment, and a figure of a report, are sent the same way.
    yours = messages.get_by_role("listitem", name="You")
    model.turns = ["One payment."]
    page.goto("/classification")
    page.get_by_text("All payers", exact=False).click()
    xk = page.get_by_role("list", name="All payers", exact=True).locator(":scope > li").filter(has_text="XK 4471")
    xk.get_by_text("See each one").click()
    xk.get_by_role("button", name="Ask about Mar 12, 2026 XK 4471").click()
    expect(yours.nth(1)).to_have_text(
        'What is the SGD\xa025.00 "XK 4471" paid on Mar 12, 2026? Which category fits it?'
    )
    expect(messages.get_by_role("listitem", name="Assistant").nth(1)).to_contain_text("One payment.")
    model.turns = ["It is your pay."]
    page.goto("/income-statement?start=2026-01-01&end=2026-03-31")
    page.get_by_role("region", name="Total income").get_by_role("link", name="Salary").click()
    page.get_by_role("button", name="Ask about this figure").click()
    expect(yours.nth(2)).to_have_text('What makes up "Salary", SGD\xa02,000.00 from Jan 1, 2026 to Mar 31, 2026?')
    expect(messages.get_by_role("listitem", name="Assistant").nth(2)).to_contain_text("It is your pay.")
    expect(question).to_have_value("")

    # The chat says what needs attention, and each card leads to its page and to a question, which is sent.
    page.get_by_label("Conversation", exact=True).select_option(label="New conversation")
    expect(messages).to_have_count(0)
    brief = page.get_by_role("region", name="Advisor brief")
    brief.get_by_text("Advisor brief").click()
    card = brief.get_by_role("listitem").filter(has_text="Needs review")
    expect(card).to_contain_text("to do. First: ")
    expect(card.get_by_role("link", name="Open")).to_have_attribute("href", "/todo")
    model.turns = ["Start with the first."]
    card.get_by_role("button", name="Ask about this").click()
    expect(yours).to_contain_text("Explain this from my books: ")
    expect(messages.get_by_role("listitem", name="Assistant")).to_contain_text("Start with the first.")
    assert_no_sideways_scroll(page)

    # In Chinese too, "问一下" sends.
    page.context.add_cookies([{"name": "locale", "value": "zh", "url": page.url}])
    model.turns = ["两笔付款。"]
    page.goto("/classification")
    page.get_by_text("所有收付款方", exact=False).click()
    xk = page.get_by_role("list", name="所有收付款方", exact=True).locator(":scope > li").filter(has_text="XK 4471")
    xk.get_by_role("button", name="问一下 XK 4471", exact=True).click()
    expect(page).to_have_url("/chat")
    expect(page.get_by_role("list", name="消息")).to_contain_text("两笔付款。")
    assert len(model.chats) == 6


@pytest.mark.uc("UC-50")
def test_a_change_that_the_chat_proposes_waits_for_the_person(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    page.set_viewport_size(PHONE)
    sign_up(page)
    drop(page, {"january.csv": FILES["january.csv"]})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(1, timeout=120_000)
    found = page.request.get("/api/transactions").json()["items"]
    one = next(of["id"] for of in found if of["memo"] == "XK 4471")
    model.turns = [
        [
            ("propose_change", {"transaction_id": one, "category": "DINING"}),
            ("propose_change", {"transaction_id": one, "remark": "Two chairs"}),
        ],
        "Confirm it on the card below.",
    ]

    page.goto("/chat")
    question = page.get_by_role("textbox", name="Question")
    question.fill("That one was dinner.")
    expect(page.get_by_role("button", name="Ask", exact=True)).to_be_enabled()
    question.press("Enter")
    cards = page.get_by_role("region", name="Proposed change")
    expect(cards).to_have_count(2)
    expect(cards.first).to_contain_text("Change the category to Dining")
    expect(cards.first).to_contain_text("XK 4471")
    assert_no_sideways_scroll(page)

    cards.nth(1).get_by_role("button", name="Leave it").click()
    expect(cards).to_have_count(1)
    assert page.request.get(f"/api/transactions/{one}").json()["changes"] == []  # nothing without the click
    cards.get_by_role("button", name="Confirm").click()
    expect(cards).to_contain_text("Done.")
    cards.get_by_role("link", name="View the transaction").click()
    expect(page.get_by_role("region", name="Category")).to_contain_text("Dining")


@pytest.mark.uc("UC-50", "UC-52")
def test_an_answer_shows_its_figures_and_changes_as_cards(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    rates.closes["USDSGD"] = "2"
    work(**model.settings, **rates.settings)
    page.set_viewport_size(PHONE)
    sign_up(page)
    drop(page, FILES)
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(len(FILES), timeout=120_000)
    found = page.request.get("/api/transactions").json()["items"]
    one = next(of["id"] for of in found if of["memo"] == "QR 7F3K")
    period = {"start_date": "2026-01-01", "end_date": "2026-03-31"}
    model.turns = [
        [
            ("get_balance_sheet", {"as_of_date": "2026-03-31"}),
            ("get_income_statement", period),
            ("search_transactions", {"text": "QR 7F3K"}),
            ("get_open_points", {}),
        ],
        [("propose_change", {"transaction_id": one, "category": "DINING"})],
        "Here it is.",
    ]

    page.goto("/chat")
    question = page.get_by_role("textbox", name="Question")
    question.fill("How am I doing?")
    expect(page.get_by_role("button", name="Ask", exact=True)).to_be_enabled()
    question.press("Enter")

    answer = page.get_by_role("list", name="Messages").get_by_role("listitem", name="Assistant")
    # A number, a chart, one transaction with its lines, what is still open, and the change that waits for a tap.
    expect(answer.get_by_role("region", name="Net worth")).to_contain_text("SGD")
    chart = answer.get_by_role("region", name="Income and spending by month")
    expect(chart.get_by_role("listitem")).to_have_count(2)  # January and March: February is in no file
    # Each month is named, with its two amounts in sight.
    expect(chart.get_by_role("listitem").first).to_contain_text("Jan 2026")
    expect(chart.get_by_role("listitem").first).to_contain_text("SGD")
    transaction = answer.get_by_role("region", name="Transaction")
    expect(transaction).to_contain_text("QR 7F3K")
    expect(transaction).to_contain_text("january.csv")
    missing = answer.get_by_role("region", name="things to confirm")
    expect(missing.get_by_role("link", name="Deal with them")).to_have_attribute("href", "/todo")
    expect(answer.get_by_role("region", name="Proposed change")).to_contain_text("Dining")
    assert_no_sideways_scroll(page)
    assert page.request.get(f"/api/transactions/{one}").json()["changes"] == []

    # A source line of the transaction opens its statement, with that line marked.
    transaction.get_by_role("link", name="View the transaction").click()
    records = page.get_by_role("region", name="Original records")
    records.get_by_role("link", name="january.csv").click()
    expect(page.get_by_role("dialog").locator('li[aria-current="true"]')).to_contain_text("QR 7F3K")
