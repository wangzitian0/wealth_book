"""The chat in a browser: a person asks, reads the answer, finds the conversation again and ends it."""

import pytest
from conftest import Breaks
from playwright.sync_api import expect
from test_screens import PHONE, assert_no_sideways_scroll, drop, page, sign_up, web  # noqa: F401 (fixtures)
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
    page.get_by_role("navigation", name="Main").get_by_role("link", name="聊天").click()
    # Under where the question is written, the page says that it goes to a model. Read once, the notice stays away.
    notice = page.get_by_role("region", name="Disclaimer")
    expect(notice).to_contain_text("is sent to the AI model provider")
    assert_no_sideways_scroll(page)
    notice.get_by_role("button", name="I understand").click()
    expect(notice).to_have_count(0)
    messages = page.get_by_role("list", name="Messages")
    question, ask = page.get_by_label("Question"), page.get_by_role("button", name="Ask", exact=True)
    expect(ask).to_be_disabled()  # there is nothing to ask yet
    brief = page.get_by_role("region", name="Advisor brief")
    expect(brief).to_contain_text("Nothing needs your attention right now.")
    brief.get_by_role("button", name="Ask AI").click()
    expect(question).to_have_value("What needs my attention now, and what is the safest next step?")
    question.fill("")
    page.get_by_role("button", name="Any unusual spending trends?").click()
    expect(question).to_have_value("Any unusual spending trends?")  # to send or to change

    question.fill("What did I spend?")
    expect(ask).to_be_enabled()  # the conversations are loaded
    question.press("Enter")
    answer = messages.get_by_role("listitem", name="Assistant")
    expect(answer.locator("p")).to_contain_text(
        ["Nothing is in your books yet.", "The above analysis is for reference only."]
    )
    expect(messages.get_by_role("listitem", name="You")).to_have_text("What did I spend?")
    expect(question).to_have_value("")

    # Under the answer: the pages that show what it was made from.
    behind = answer.get_by_role("navigation", name="Behind this answer")
    expect(behind.get_by_role("link")).to_have_text(["Balance sheet, Mar 31, 2026", "审计"])
    behind.get_by_role("link", name="Balance sheet, Mar 31, 2026").click()
    expect(page).to_have_url("/?report=balance-sheet&end=2026-03-31")
    page.get_by_role("navigation", name="Main").get_by_role("link", name="聊天").click()
    expect(page).to_have_url("/chat")

    # The conversation is there after a reload, and goes on.
    page.reload()
    expect(page.get_by_label("Conversation")).to_contain_text("What did I spend?")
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
    page.get_by_label("Conversation").select_option(label="What did I spend?")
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


@pytest.mark.uc("UC-17")
def test_a_person_asks_about_an_item_and_keeps_the_question_when_no_answer_comes(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    rates.closes["USDSGD"] = "2"
    work(**model.settings, **rates.settings)
    page.set_viewport_size(PHONE)
    sign_up(page)
    drop(page, FILES)
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(len(FILES), timeout=120_000)
    nav = page.get_by_role("navigation", name="Main")
    nav.get_by_role("link", name="更多").click()  # a phone has the screens beside its tabs here
    page.get_by_role("main").get_by_role("link", name="待确认").click()
    assert_no_sideways_scroll(page)

    # The question about an item waits in the chat: the person sends it, or changes it first.
    page.get_by_role("button", name="Ask about XK 4471", exact=True).click()
    expect(page).to_have_url("/chat")
    question, ask = page.get_by_label("Question"), page.get_by_role("button", name="Ask", exact=True)
    # A page writes a no-break space between a currency and its amount.
    asked = (
        'What are the payments to "XK 4471", SGD\xa0115.00 in all? Paid 2 times, and no file says what for. '
        "Which category fits them?"
    )
    expect(question).to_have_value(asked)
    assert model.chats == []

    # The reply breaks off: the question is back where it was written.
    model.turns = [Breaks("These payments "), "These are two payments to XK 4471."]
    expect(ask).to_be_enabled()
    ask.click()
    expect(page.get_by_role("alert").filter(has_text="ask it again")).to_be_visible()
    expect(question).to_have_value(asked)
    messages = page.get_by_role("list", name="Messages")
    expect(messages).to_have_count(0)
    ask.click()
    expect(messages.get_by_role("listitem", name="Assistant")).to_contain_text("two payments to XK 4471")
    expect(question).to_have_value("")
    page.reload()
    expect(messages).to_have_count(1)
    expect(question).to_have_value("")  # it waited once

    # One payment, and a figure of a report, can be asked about as well.
    nav.get_by_role("link", name="更多").click()
    page.get_by_role("main").get_by_role("link", name="收款方").click()
    xk = page.get_by_role("list", name="Payers", exact=True).locator(":scope > li").filter(has_text="XK 4471")
    xk.get_by_text("The payments").click()
    xk.get_by_role("button", name="Ask about XK 4471 on Mar 12, 2026").click()
    expect(question).to_have_value('What was "XK 4471", SGD\xa025.00 paid on Mar 12, 2026? Which category fits it?')
    nav.get_by_role("link", name="首页").click()
    page.get_by_role("navigation", name="Reports").get_by_role("link", name="Income statement").click()
    page.get_by_role("button", name="Custom period").click()
    page.get_by_label("From", exact=True).fill("2026-01-01")
    page.get_by_label("To", exact=True).fill("2026-03-31")
    page.get_by_role("button", name="Show").click()
    # The year so far shows the same figure, and stays on the screen until the period that was asked for is there.
    expect(page.get_by_text("Jan 1, 2026 to Mar 31, 2026, in SGD")).to_be_visible()
    page.get_by_role("button", name="Income - Salary").click()
    page.get_by_role("dialog").get_by_role("button", name="Ask about this figure").click()
    expect(question).to_have_value('What makes up "Income - Salary", SGD\xa02,000.00 from Jan 1, 2026 to Mar 31, 2026?')

    # Home says what needs attention, and each card leads to its page and to the chat.
    nav.get_by_role("link", name="首页").click()
    brief = page.get_by_role("region", name="Advisor brief")
    card = brief.get_by_role("listitem").filter(has_text="Needs review")
    expect(card).to_contain_text("open. First: ")
    expect(card.get_by_role("link", name="Open")).to_have_attribute("href", "/to-confirm")
    card.get_by_role("button", name="Ask about this").click()
    expect(page).to_have_url("/chat")
    assert question.input_value().startswith("Explain this from my books: ")
    assert_no_sideways_scroll(page)
    assert len(model.chats) == 2  # nothing was sent by itself
