"""The open list in a browser: after an upload a person sees what no file says, the most money first, and says
what it was."""

from datetime import datetime
from string import ascii_uppercase

import pytest
from playwright.sync_api import expect
from test_clean_file import EXPORT, a_model_of_the_clean_files
from test_pictures import a_model_of_the_cheques, pdf
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    AREA,
    PHONE,
    assert_above_the_bar,
    assert_no_sideways_scroll,
    bell,
    booked,
    drop,
    go,
    open_sheet,
    page,
    pick,
    sign_up,
    web,
)
from test_to_confirm import FILES, MARCH, a_model_of_these_files, export


def test_a_person_sees_what_is_open_and_says_what_it_was(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    rates.closes["USDSGD"] = "2"
    work(**model.settings, **rates.settings)
    page.clock.set_fixed_time(datetime(2026, 4, 15))  # which statements are missing hangs on today
    sign_up(page)
    listed = page.get_by_role("list", name="Files", exact=True)
    drop(page, {"broken.pdf": b"%PDF-1.4 and nothing more"})
    expect(listed.get_by_text("Failed", exact=True)).to_have_count(1, timeout=120_000)
    # The last file to end asks what the payers are, before it says that it is in the books.
    drop(page, FILES)
    expect(booked(listed)).to_have_count(len(FILES), timeout=120_000)
    # The list of files says which of them do not add up.
    expect(listed.get_by_text("Does not add up", exact=True).first).to_be_visible()
    # Which months of each account the files hold, on a page of its own. February of the one is in no file.
    page.get_by_role("link", name="See which months are missing").click()
    expect(page.get_by_role("region", name="Statement coverage")).to_contain_text(
        "1 statement missing · 1 account not uploaded lately"
    )
    accounts = page.get_by_role("list", name="Accounts")
    everyday = accounts.get_by_role("listitem", name="2333 SGD", exact=True)
    expect(everyday.get_by_role("img")).to_have_count(12)  # the year, month by month
    for name in ("Jan 2026: held", "Feb 2026: missing", "Mar 2026: held"):
        expect(everyday.get_by_role("img", name=name)).to_be_visible()
    # A row opens its account, month by month. A month that no file holds opens where files are dropped.
    everyday.get_by_role("link").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("2333 SGD")
    for month in ("Jan 2026", "Mar 2026"):
        expect(page.get_by_role("button", name=f"2333 SGD, {month}: held")).to_be_visible()
    expect(page.get_by_role("img", name="Feb 2026: missing")).to_be_visible()
    expect(page.get_by_role("main")).to_contain_text("No statement for Feb 2026.")
    page.get_by_role("button", name="Upload statements").click()
    sheet = page.get_by_role("dialog", name="Upload statements of 2333")
    expect(sheet.get_by_text(AREA)).to_be_in_viewport()
    sheet.get_by_role("button", name="Close").click()
    expect(page.get_by_role("main")).to_contain_text("The latest file reaches Mar 31, 2026")
    expect(page.get_by_role("main")).to_contain_text("Balance SGD 2,485.00.")
    page.get_by_role("link", name="‹ Statement coverage").click()
    accounts.get_by_role("listitem", name="5666 USD", exact=True).get_by_role("link").click()
    expect(page.get_by_role("main")).to_contain_text("Old")

    # What is to do is counted on the bell, which every page has: three points, the payers that nobody could sort as
    # one thing, and the statements as another.
    nav = page.get_by_role("navigation", name="Main")
    waiting = bell(page)
    expect(waiting).to_have_text("5")
    nav.get_by_role("link", name="Home").click()
    page.get_by_role("link", name="5 items to do").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("To do")
    statements = page.get_by_role("region", name="Statements to upload")
    expect(statements).to_contain_text("2333 SGD: Feb 2026 missing")
    expect(statements).to_contain_text("5666 USD: not uploaded since Jan 2026")
    open_points = page.get_by_role("list", name="To do", exact=True).locator(":scope > li")
    expect(open_points).to_have_count(3)
    for place, words in enumerate(["broken.pdf", "No statement for Feb 2026.", "do not add up"]):
        expect(open_points.nth(place)).to_contain_text(words)
    # The payers are listed on one card, which leads to where they are sorted.
    to_sort = page.get_by_role("region", name="Payers to sort")
    for words in ("3 payers have no category", "XK 4471", "SGD 115.00", "QR 7F3K", "ZB TRADING", "USD 60.00"):
        expect(to_sort).to_contain_text(words)
    to_sort.get_by_role("link", name="Say what they were").click()
    expect(page).to_have_url("/classification")
    page.get_by_text("All payers", exact=False).click()
    payers = page.get_by_role("list", name="All payers", exact=True).locator(":scope > li")
    payer = payers.filter(has_text="XK 4471")
    payer.get_by_text("See each one").click()
    expect(payer.get_by_role("list", name="Each payment of XK 4471").get_by_role("listitem")).to_have_count(2)

    # Several answers are chosen and saved together. A word on a payer files all of its payments.
    for name, category in {"XK 4471": "Utilities", "QR 7F3K": "Dining", "ZB TRADING": "Shopping"}.items():
        pick(page, payers.filter(has_text=name), f"Category of {name}", category)
    expect(waiting).to_have_text("5")  # nothing is said until it is saved
    # An account that is not there yet is named with the answer.
    rent = payers.filter(has_text="XK 4471")
    rent.get_by_role("button", name="Book to my own account").first.click()
    rent.get_by_label("Account for XK 4471", exact=True).fill("Storage unit")
    # On a phone, one row of tabs stands at the bottom. It covers neither what saves the answers nor the end of a page,
    # and the pages that it has no room for are under More.
    wide = page.viewport_size
    page.set_viewport_size(PHONE)
    rent.scroll_into_view_if_needed()
    assert_above_the_bar(page, page.get_by_role("button", name="Save 3 answers"))
    assert_above_the_bar(page, page.get_by_role("button", name="Discard"))
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    bar = page.get_by_role("navigation", name="Main")
    expect(bar.get_by_role("link")).to_have_text(["Home", "Audit", "Chat", "More"])
    expect(waiting).to_have_text("5")  # the bell stands at the head of the phone's page
    page.set_viewport_size(wide)
    # What is chosen and not saved is still there after a look at another page, and after a reload.
    go(page, "Journal")
    expect(page.get_by_role("heading", level=1)).to_have_text("Journal")
    go(page, "Classification")
    page.get_by_text("All payers", exact=False).click()
    expect(rent.get_by_label("Account for XK 4471", exact=True)).to_have_value("Storage unit")
    page.reload()
    page.get_by_text("All payers", exact=False).click()
    qr = payers.filter(has_text="QR 7F3K").get_by_role("button", name="Category of QR 7F3K", exact=True)
    expect(qr).to_have_text("Dining")
    expect(rent.get_by_label("Account for XK 4471", exact=True)).to_have_value("Storage unit")
    page.get_by_role("button", name="Save 3 answers").click()
    expect(waiting).to_have_text("4")  # the card of the payers has gone
    # Every payer is listed with its answer to change or to take back.
    xk = payers.filter(has_text="XK 4471")
    expect(xk).to_contain_text("You said what it is. Booked to your account Storage unit.")
    xk.get_by_text("See each one").click()
    pick(page, xk, "Category of Mar 12, 2026 XK 4471", "Dining")
    page.get_by_role("button", name="Save 1 answer").click()
    expect(xk).to_have_count(2)
    pick(page, xk.filter(has_text="SGD 90.00"), "Category of XK 4471", "Take back my answer")
    page.get_by_role("button", name="Save 1 answer").click()
    expect(xk.filter(has_text="SGD 90.00")).to_contain_text("No file says what it was for")

    # A statement names no payee for a cheque; the picture in the file does, and the list says so.
    a_model_of_the_cheques(model)
    go(page, "Files")
    drop(page, {"march.pdf": pdf("March")})
    expect(booked(listed)).to_have_count(len(FILES) + 1, timeout=120_000)
    go(page, "Classification")
    page.get_by_text("All payers", exact=False).click()
    league = payers.filter(has_text="City League")
    league.get_by_text("See each one").click()
    expect(league.get_by_role("list", name="Each payment of City League")).to_contain_text(
        "CHECK 101 · paid to City League, for fees"
    )

    # A person has the payers judged once more, here by a model that has learnt what it did not know.
    judge = model.judges
    model.judges = lambda listed: [{**said, "category": "OFFICE", "why": "learnt"} for said in judge(listed)]
    page.get_by_role("button", name="Judge the payers again").click()
    expect(page.get_by_text("Judged", exact=False)).to_be_visible(timeout=120_000)
    expect(payers.filter(has_text="City League").get_by_role("button", name="Category of City League")).to_have_text(
        "Office and services"
    )

    # Nothing of this is left to the next person at the browser.
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url("/login")
    assert page.evaluate("sessionStorage.length") == 0


@pytest.mark.uc("UC-14")
def test_a_person_sees_on_a_file_by_how_much_its_rows_fall_short(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"march.csv": MARCH})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(1, timeout=120_000)

    open_sheet(page, "march.csv").get_by_role("link", name="march.csv", exact=True).click()
    short = "The rows do not reach the printed closing balance: they differ by SGD 10.00."
    expect(page.get_by_text(short)).to_be_visible()


@pytest.mark.uc("UC-19")
def test_a_person_uploads_a_clean_file_and_has_nothing_to_do(page, work, model, rates):  # noqa: F811
    a_model_of_the_clean_files(model)
    work(**model.settings, **rates.settings)
    page.clock.set_fixed_time(datetime(2026, 5, 15))  # April is the latest month that there can be a statement of
    sign_up(page)
    drop(page, {"april.csv": EXPORT})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(1, timeout=120_000)

    # The bell counts nothing, the list is empty, and the reports say that nothing is open.
    waiting = bell(page)
    waiting.click()
    expect(page.get_by_text("There is nothing for you to do.")).to_be_visible()
    expect(waiting).to_have_text("")
    page.goto("/reports?report=quality&end=2026-04-30")
    expect(page.get_by_test_id("quality-score")).to_have_text("100 of 100")
    page.goto("/reports?report=packages&start=2026-04-01&end=2026-04-30")
    readiness = page.get_by_role("region", name="Readiness")
    expect(readiness).to_contain_text("Ready")
    expect(readiness).to_contain_text("Nothing is open.")


# Payer AA paid 11, AB 12, and so on: the last one is the most.
PAYERS = [f"PAYEE {first}{second}" for first in "AB" for second in ascii_uppercase][:25]


def statement(number: str, start: str, end: str, opening: int, *spent: tuple[str, int]) -> bytes:
    rows = [f"{start},{payer},-{amount}.00" for payer, amount in spent]
    closing = opening - sum(amount for _, amount in spent)
    return export("Everyday account of", number, start, end, f"{opening}.00", f"{closing}.00", *rows)


PAID = [(payer, 11 + at) for at, payer in enumerate(PAYERS)]
GAPPED = {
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
    drop(page, GAPPED)
    expect(booked(page.get_by_role("list", name="Files", exact=True))).to_have_count(len(GAPPED), timeout=120_000)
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


def test_a_choice_not_yet_saved_holds_when_a_newer_payment_gets_into_the_books(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    listed = page.get_by_role("list", name="Files", exact=True)
    drop(page, {"january.csv": FILES["january.csv"]})
    expect(booked(listed)).to_have_count(1, timeout=120_000)
    go(page, "Classification")
    page.get_by_text("All payers", exact=False).click()
    payers = page.get_by_role("list", name="All payers", exact=True).locator(":scope > li")
    xk = payers.filter(has_text="XK 4471")
    pick(page, xk, "Category of XK 4471", "Utilities")

    go(page, "Files")
    drop(page, {"march.csv": MARCH})
    expect(booked(listed)).to_have_count(2, timeout=120_000)
    go(page, "Classification")
    page.get_by_text("All payers", exact=False).click()
    xk.get_by_text("See each one").click()
    expect(xk.get_by_role("list", name="Each payment of XK 4471").get_by_role("listitem")).to_have_count(2)
    expect(xk.get_by_role("button", name="Category of XK 4471", exact=True)).to_have_text("Utilities")
    page.get_by_role("button", name="Save 1 answer").click()
    expect(xk).to_contain_text("You said what it is.")
