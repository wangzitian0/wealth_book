"""An account with a gap of years and many payers, on a phone: the pages name the same missing months, open on a year
that has statements, and show long lists a part at a time. The statements are invented."""

from datetime import datetime
from string import ascii_uppercase

import pytest
from playwright.sync_api import expect
from test_screens import (  # noqa: F401 (the journeys' fixtures)
    PHONE,
    assert_no_sideways_scroll,
    booked,
    drop,
    page,
    sign_up,
    web,
)
from test_to_confirm import a_model_of_these_files, export

# Payer AA paid 11, AB 12, and so on: the last one is the most.
PAYERS = [f"PAYEE {first}{second}" for first in "AB" for second in ascii_uppercase][:25]


def statement(number: str, start: str, end: str, opening: int, *spent: tuple[str, int]) -> bytes:
    rows = [f"{start},{payer},-{amount}.00" for payer, amount in spent]
    closing = opening - sum(amount for _, amount in spent)
    return export("Everyday account of", number, start, end, f"{opening}.00", f"{closing}.00", *rows)


PAID = [(payer, 11 + at) for at, payer in enumerate(PAYERS)]
FILES = {
    # One account: three months of 2022, nothing for over two years, then half a year. Three more to fill the to-do card.
    "spring.csv": statement("111-222-333", "2022-03-01", "2022-05-31", 5000, *PAID[:12]),
    "later.csv": statement("111-222-333", "2025-01-01", "2025-06-30", 3000, *PAID[12:]),
    "second.csv": statement("444-555-001", "2025-06-01", "2025-06-30", 100, ("PAYEE AA", 1)),
    "third.csv": statement("444-555-002", "2025-06-01", "2025-06-30", 100, ("PAYEE AA", 1)),
    "fourth.csv": statement("444-555-003", "2025-06-01", "2025-06-30", 100, ("PAYEE AA", 1)),
}


@pytest.mark.uc("UC-06")
def test_a_gap_of_years_and_many_payers_stay_readable(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    page.clock.set_fixed_time(datetime(2027, 1, 1))  # a year and a half after the last statement
    sign_up(page)
    drop(page, FILES)
    expect(booked(page.get_by_role("list", name="Files", exact=True))).to_have_count(len(FILES), timeout=120_000)
    page.set_viewport_size(PHONE)

    # Coverage opens on the latest year that a file holds, and says in which years the months are missing.
    page.goto("/coverage")
    covered = page.get_by_role("region", name="Statement coverage")
    expect(covered).to_contain_text("31 statements missing · 4 accounts not uploaded lately")
    everyday = page.get_by_role("list", name="Accounts").get_by_role("listitem", name="2333 SGD", exact=True)
    expect(everyday.get_by_role("img", name="Jan 2025: held")).to_be_visible()
    expect(everyday.get_by_role("img", name="Jul 2025: not uploaded yet")).to_be_visible()
    expect(covered.get_by_role("group", name="Missing by year").get_by_role("button")).to_have_text(
        ["2022: 7 missing", "2023: 12 missing", "2024: 12 missing"]
    )
    assert_no_sideways_scroll(page)
    covered.get_by_role("button", name="2022: 7 missing").click()
    expect(everyday.get_by_role("img", name="Jun 2022: missing")).to_be_visible()

    # The account says the months that the to-do list says, once.
    everyday.get_by_role("link").click()
    main = page.get_by_role("main")
    expect(main).to_contain_text("No statement for Jun 2022–Dec 2024.")
    expect(main.get_by_text("No statement for", exact=False)).to_have_count(1)
    expect(main).not_to_contain_text("No file covers")

    # To do names a few accounts, each once with its currency, and a few payers.
    page.goto("/todo")
    statements = page.get_by_role("region", name="Statements to upload")
    expect(statements).to_contain_text("2333 SGD: Jun 2022–Dec 2024 missing; not uploaded since Jun 2025")
    expect(statements.get_by_role("listitem")).to_have_count(4)  # three accounts and the way to the rest
    expect(statements.get_by_role("link", name="1 more account")).to_have_attribute("href", "/coverage")
    # The point of the books about the same gap says the same months.
    expect(page.get_by_role("list", name="To do", exact=True)).to_contain_text("No statement for Jun 2022–Dec 2024.")
    to_sort = page.get_by_role("region", name="Payers to sort")
    expect(to_sort.get_by_role("listitem")).to_have_count(5)
    expect(to_sort.get_by_role("link", name="20 more payers")).to_have_attribute("href", "/classification")

    # Classification lists ten payers, the most money first, in rows, and more when asked.
    page.goto("/classification")
    waiting = page.get_by_role("region", name="To sort")
    rows = waiting.get_by_role("listitem")
    expect(rows).to_have_count(10)
    expect(rows.first).to_contain_text("PAYEE AY")
    assert rows.first.bounding_box()["height"] <= 90
    assert_no_sideways_scroll(page)
    waiting.get_by_role("button", name="Show more (15 left)").click()
    expect(rows).to_have_count(20)
