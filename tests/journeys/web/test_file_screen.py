"""The page of one file in a browser: a person sees its pages beside its rows, sees what each row is, and corrects
it there."""

import time

from playwright.sync_api import expect
from test_file_page import EVERYDAY, FOREIGN, JAR, LAYOUT, LOOSE, SAVINGS, judges, sheets
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    bell,
    booked,
    close_sheet,
    drop,
    go,
    open_sheet,
    page,
    pick,
    sign_up,
    web,
)


def open_file(page, name: str) -> None:  # noqa: F811
    open_sheet(page, name).get_by_role("link", name=name, exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text(name)


def files_in_the_books(page, files: dict[str, bytes]) -> None:  # noqa: F811
    drop(page, files)
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(len(files), timeout=120_000)


def test_a_person_corrects_the_rows_on_the_page_of_a_file(page, work, model, rates):  # noqa: F811
    model.judges = judges
    model.says("Everyday account", LAYOUT)
    model.says("Savings account", LAYOUT)
    work(**model.settings, **rates.settings)
    sign_up(page)
    files_in_the_books(page, {"everyday.csv": EVERYDAY, "savings.csv": SAVINGS})
    open_file(page, "everyday.csv")

    rows = page.get_by_role("list", name="Rows").get_by_role("listitem")
    expect(page.get_by_role("link", name="2 to confirm · shown first")).to_be_visible()
    expect(rows.first).to_contain_text("KOPI CORNER")  # what nobody knows comes first
    kopi = rows.filter(has_text="KOPI CORNER")
    first = page.get_by_role("button", name="Category of KOPI CORNER on Feb 5, 2026")
    second = page.get_by_role("button", name="Category of KOPI CORNER on Feb 9, 2026")
    expect(first).to_have_text("To confirm")

    # One word on a payer holds for all its rows, at once.
    pick(page, page, "Category of KOPI CORNER on Feb 5, 2026", "Dining")
    expect(second).to_have_text("Dining")
    expect(kopi.get_by_text("You said, for all from this payer")).to_have_count(2)
    page.get_by_label("Change one row only").check()
    pick(page, page, "Category of KOPI CORNER on Feb 9, 2026", "Groceries")
    expect(kopi.get_by_text("You said, for this row")).to_have_count(1)
    expect(first).to_have_text("Dining")
    pick(page, page, "Category of KOPI CORNER on Feb 9, 2026", "Take back my answer")
    expect(second).to_have_text("Dining")

    # The other side of a transfer is named, and leads to its file.
    moved = rows.filter(has_text="TRANSFER TO SAVINGS")
    moved.get_by_role("link", name="Between your own accounts: Invented Bank 5666, Feb 6, 2026").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("savings.csv")
    expect(page.get_by_role("link", name="Between your own accounts: Invented Bank 2333, Feb 6, 2026")).to_be_visible()

    # A row can be asked about.
    page.get_by_role("button", name="Ask about TRANSFER FROM EVERYDAY on Feb 6, 2026").click()
    expect(page).to_have_url("/chat")


PRINTED = {
    "institution": "Invented Bank",
    "accounts": [
        {
            "account_number": "777-888-999",
            "currency": "SGD",
            "transactions": [{"date": "2026-02-03", "description": "BOOK SHOP", "amount": "12.00", "direction": "OUT"}],
        }
    ],
}


def test_the_pages_of_a_file_stand_beside_its_rows(page, work, model, rates):  # noqa: F811
    model.sees = lambda pictures: PRINTED
    work(**model.settings, **rates.settings)
    sign_up(page)
    files_in_the_books(page, {"statement.pdf": sheets("Page one", "Page two")})
    open_file(page, "statement.pdf")

    pages = page.get_by_role("region", name="Pages of the file")
    expect(pages.get_by_role("img")).to_have_count(2)
    first = pages.get_by_role("img", name="Page 1")
    expect(first).to_have_js_property("complete", True)
    assert first.evaluate("image => image.naturalWidth") > 600
    rows = page.get_by_role("list", name="Rows")
    expect(rows).to_be_visible()
    beside, under = pages.bounding_box(), rows.bounding_box()
    assert beside["x"] + beside["width"] <= under["x"]  # side by side on a wide screen
    page.set_viewport_size({"width": 390, "height": 844})
    assert pages.bounding_box()["y"] < rows.bounding_box()["y"]
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

    # Read again with words that it prints and a page to look at closely.
    page.get_by_text("Read with a hint").click()
    page.get_by_label("Keywords in statement.pdf").fill("BOOK SHOP, fee")
    page.get_by_label("Pages of statement.pdf to look at closely").fill("2")
    page.get_by_role("button", name="Read with this hint").click()
    deadline = time.monotonic() + 120
    while 'Keywords: ["BOOK SHOP", "fee"] Target pages: [2]' not in model.prompts[-1]:
        assert time.monotonic() < deadline, model.prompts[-1][-300:]
        page.wait_for_timeout(200)
    # Every attempt is listed with what it was told and what it found.
    attempts = page.get_by_role("region", name="Reading attempts").get_by_role("listitem")
    expect(attempts).to_have_count(2, timeout=120_000)
    expect(attempts.first).to_contain_text("Keywords: BOOK SHOP, fee")
    expect(attempts.first).to_contain_text("Invented Bank 8999")
    expect(attempts.last).to_contain_text("Attempt 1")


def test_a_person_names_the_bank_with_an_upload(page, work, model, rates):  # noqa: F811
    model.says("Everyday account", {key: value for key, value in LAYOUT.items() if key != "institution"})
    work(**model.settings, **rates.settings)
    sign_up(page)
    page.get_by_text("Say what the next files are").click()
    bank = page.get_by_label("Bank of the next files")
    # The usual banks are offered, and any other can be written.
    offered = page.locator(f"#{bank.get_attribute('list').replace(':', '\\:')} option")
    assert offered.count() >= 10
    bank.fill("Kite Credit Union")
    files_in_the_books(page, {"everyday.csv": EVERYDAY})
    open_file(page, "everyday.csv")
    expect(page.get_by_role("region", name="Kite Credit Union · 2333")).to_contain_text("Kite Credit Union 2333")


def test_a_person_is_asked_what_a_file_does_not_name(page, work, model, rates):  # noqa: F811
    model.says("Travel account", {key: value for key, value in LAYOUT.items() if key != "currency"})
    unnamed = {key: value for key, value in LAYOUT.items() if key not in ("account_cell", "institution")}
    model.says("Wallet export", unnamed)
    model.says("Jar export", unnamed | {"currency": "SGD"})
    rates.closes["JPYSGD"] = "0.009"
    work(**model.settings, **rates.settings)
    sign_up(page)
    files_in_the_books(page, {"foreign.csv": FOREIGN, "loose.csv": LOOSE, "jar.csv": JAR})
    bell(page).click()
    listed = page.get_by_role("list", name="To do").locator(":scope > li")

    # What no file says stands before the money, and is answered there.
    expect(listed.first).to_contain_text("The file names no currency, so the amounts are taken as SGD for now.")
    listed.filter(has_text="foreign.csv").get_by_role("button", name="Answer").click()
    currency = page.get_by_role("form", name="Questions on foreign.csv")
    currency.get_by_role("combobox").select_option("JPY")
    currency.get_by_role("button", name="Confirm").click()
    expect(currency).to_have_count(0)

    # Where no account of theirs is the one, the person adds it where they are asked.
    listed.filter(has_text="jar.csv").get_by_role("button", name="Answer").click()
    jar = page.get_by_role("form", name="Questions on jar.csv")
    jar.get_by_label("Which account jar.csv is of").select_option(label="Add a new account…")
    jar.get_by_label("Name of the new account of jar.csv").fill("Kitchen jar")
    jar.get_by_label("Kind of the new account of jar.csv").select_option(label="Bank account or cash")
    jar.get_by_role("button", name="Confirm").click()
    expect(jar).to_have_count(0)

    # On the list of files, the question stands at its file.
    go(page, "Files")
    # Looked for in the list of files: the page before it has a form of the same name until it is gone.
    account = open_sheet(page, "loose.csv").get_by_role("form", name="Questions on loose.csv")
    account.get_by_label("Bank that loose.csv is from").fill("Kite Credit Union")
    account.get_by_role("button", name="Confirm").click()
    expect(account).to_have_count(0)
    close_sheet(page)
    open_file(page, "loose.csv")
    expect(page.get_by_role("region", name="Kite Credit Union")).to_be_visible()
    go(page, "Files")
    open_file(page, "jar.csv")
    expect(page.get_by_role("region", name="No institution named")).to_contain_text("Kitchen jar")
