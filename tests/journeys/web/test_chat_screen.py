"""The chat in a browser: a person asks, reads the answer, finds the conversation again and ends it."""

import pytest
from conftest import Breaks
from playwright.sync_api import expect
from test_screens import PHONE, assert_no_sideways_scroll, drop, page, sign_up, web  # noqa: F401 (fixtures)
from test_to_confirm import FILES, a_model_of_these_files


@pytest.mark.uc("UC-50")
def test_a_person_asks_about_their_money(page, model):  # noqa: F811
    model.turns = [
        [("search_transactions", {"direction": "out"})],
        "Nothing is in your books yet.",
        "Upload a statement first.",
    ]
    page.set_viewport_size(PHONE)
    sign_up(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Chat").click()
    messages = page.get_by_role("list", name="Messages")
    question, ask = page.get_by_label("Question"), page.get_by_role("button", name="Ask")
    expect(ask).to_be_disabled()  # there is nothing to ask yet
    page.get_by_role("button", name="Is anything unusual in my payments?").click()
    expect(question).to_have_value("Is anything unusual in my payments?")  # to send or to change

    question.fill("What did I spend?")
    expect(ask).to_be_enabled()  # the conversations are loaded
    question.press("Enter")
    answer = messages.get_by_role("listitem", name="Assistant")
    expect(answer).to_have_text("Nothing is in your books yet.\n\nThe above analysis is for reference only.")
    expect(messages.get_by_role("listitem", name="You")).to_have_text("What did I spend?")
    expect(question).to_have_value("")

    # The conversation is there after a reload, and goes on.
    page.reload()
    expect(page.get_by_label("Conversation")).to_contain_text("What did I spend?")
    expect(answer).to_have_count(1)
    question.fill("What now?")
    ask.click()
    expect(answer).to_have_count(2)
    expect(answer.nth(1)).to_contain_text("Upload a statement first.")
    assert [of["role"] for of in model.chats[-1]["messages"]] == ["system", "user", "assistant", "user"]
    assert_no_sideways_scroll(page)

    page.get_by_label("Conversation").select_option(label="New conversation")
    expect(messages).to_have_count(0)
    page.get_by_label("Conversation").select_option(label="What did I spend?")
    expect(answer).to_have_count(2)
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
    nav.get_by_role("link", name="To confirm").click()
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
    nav.get_by_role("link", name="Payers").click()
    xk = page.get_by_role("list", name="Payers", exact=True).locator(":scope > li").filter(has_text="XK 4471")
    xk.get_by_text("The payments").click()
    xk.get_by_role("button", name="Ask about XK 4471 on Mar 12, 2026").click()
    expect(question).to_have_value('What was "XK 4471", SGD\xa025.00 paid on Mar 12, 2026? Which category fits it?')
    nav.get_by_role("link", name="Reports").click()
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
    assert len(model.chats) == 2  # nothing was sent by itself
