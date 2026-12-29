"""The chat in a browser: a person asks, reads the answer, finds the conversation again and ends it."""

import pytest
from playwright.sync_api import expect
from test_screens import PHONE, assert_no_sideways_scroll, page, sign_up, web  # noqa: F401 (fixtures)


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
