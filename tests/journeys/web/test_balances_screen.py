"""A number with two balances in a browser: a person is asked about the one that a statement leaves out, answers, and
takes the answer back on the account. The statements are invented."""

import pytest
from playwright.sync_api import expect
from test_balances import DEPOSIT, JANUARY, MATURED, SAVINGS, statement
from test_file_page import judged_as, sheets
from test_screens import (  # noqa: F401 (the journeys' fixtures)
    PHONE,
    assert_no_sideways_scroll,
    drop,
    page,
    sign_up,
    web,
)


@pytest.mark.uc("UC-03")
def test_a_person_says_that_a_balance_is_closed_and_takes_it_back(page, work, model):  # noqa: F811
    model.judges = judged_as({"INTEREST": "INTEREST_INCOME", "DEPOSIT MATURED": "TO_CONFIRM"})
    model.sees = lambda pictures: JANUARY
    work(**model.settings)
    sign_up(page)
    listed = page.get_by_role("list", name="Files", exact=True)
    drop(page, {"january.pdf": sheets("January")})
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)
    model.sees = lambda pictures: statement("2026-02-28", MATURED)
    drop(page, {"february.pdf": sheets("February")})
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(2, timeout=120_000)

    page.set_viewport_size(PHONE)
    page.goto("/todo")
    point = page.get_by_role("listitem").filter(has_text="does not list it")
    expect(point).to_contain_text(DEPOSIT)
    expect(point).to_contain_text("SGD 500.00")
    point.get_by_role("button", name="Answer").click()
    expect(point.get_by_role("button", name="Still there")).to_be_visible()
    point.get_by_role("button", name="Closed").click()
    expect(point).to_have_count(0)

    page.goto("/accounts")
    page.get_by_role("button", name=f"Open {DEPOSIT}").click()
    opened = page.get_by_role("dialog", name=DEPOSIT)
    expect(opened).to_contain_text("Closed: its balance of Jan 31, 2026, SGD 500.00, ends on Feb 28, 2026.")
    names = opened.get_by_role("list", name="On the statements")
    expect(names).to_contain_text("Time deposit")
    expect(names).to_contain_text("Listed for the first time")
    opened.get_by_role("button", name="Undo").click()
    expect(opened).to_contain_text("Is it still there?")
    assert_no_sideways_scroll(page)

    # The other balance of the number is one step away.
    opened.get_by_role("button", name=SAVINGS).click()
    expect(page.get_by_role("dialog", name=SAVINGS)).to_contain_text("Other balances of this account number:")
