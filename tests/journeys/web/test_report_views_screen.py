"""The reports in a browser: with something left out, and a package on paper. The export and every figure are
invented."""

import re

import pypdfium2
import pytest
from playwright.sync_api import expect
from test_in_transit import TRANSFER, a_model_of_the_transfer
from test_reports import LAYOUT
from test_screens import (  # noqa: F401 (the journeys' fixtures)
    PHONE,
    assert_no_sideways_scroll,
    drop,
    go,
    page,
    sign_up,
    total,
    web,
)
from test_values_screen import type_value

EVERYDAY = (
    b"Everyday account of,555-000-888\n"
    b"From,2026-03-01,To,2026-03-31,Opening,100.00,Closing,3090.00\n"
    b"Date,Details,Amount\n"
    b"2026-03-20,SERVICE CHARGE,-10.00\n"
    b"2026-03-31,SALARY ACME,3000.00\n"
)
MARCH = "start=2026-03-01&end=2026-03-31"
# Rent, and three small things.
SPENDING = (
    b"Everyday account of,555-000-888\n"
    b"From,2026-03-01,To,2026-03-31,Opening,100.00,Closing,2055.00\n"
    b"Date,Details,Amount\n"
    b"2026-03-02,HARBOUR RENT,-1000.00\n"
    b"2026-03-05,GREEN GROCER,-20.00\n"
    b"2026-03-09,NOODLE BAR,-15.00\n"
    b"2026-03-20,SERVICE CHARGE,-10.00\n"
    b"2026-03-31,SALARY ACME,3000.00\n"
)
SPRING = "start=2026-03-01&end=2026-04-30"
# Twenty payments that are known and one that no file names, and a second account that the files first show in April.
FIRST_ACCOUNT = (
    b"Everyday account of,555-000-888\n"
    b"From,2026-03-01,To,2026-03-31,Opening,100.00,Closing,3056.00\n"
    b"Date,Details,Amount\n"
    + b"".join(f"2026-03-{day:02d},SERVICE CHARGE,-1.00\n".encode() for day in range(1, 20))
    + b"2026-03-20,XK 4471,-25.00\n"
    + b"2026-03-31,SALARY ACME,3000.00\n"
)
SECOND_ACCOUNT = (
    b"Everyday account of,555-000-999\n"
    b"From,2026-04-01,To,2026-04-30,Opening,200.00,Closing,2200.00\n"
    b"Date,Details,Amount\n"
    b"2026-04-30,SALARY ACME,2000.00\n"
)


def book(page, work, model) -> None:  # noqa: F811
    said = {"SALARY ACME": "SALARY", "SERVICE CHARGE": "FEES"}
    model.judges = lambda payers: [
        {"index": of["index"], "category": said[of["text"]], "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    work(**model.settings)
    sign_up(page)
    drop(page, {"everyday.csv": EVERYDAY})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)


def test_the_small_parts_of_a_side_stand_together_and_open(page, work, model):  # noqa: F811
    said = {
        "SALARY ACME": "SALARY",
        "HARBOUR RENT": "HOUSING",
        "GREEN GROCER": "GROCERIES",
        "NOODLE BAR": "DINING",
        "SERVICE CHARGE": "FEES",
    }
    model.judges = lambda payers: [
        {"index": of["index"], "category": said[of["text"]], "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    work(**model.settings)
    sign_up(page)
    drop(page, {"march.csv": SPENDING})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    page.goto(f"/income-statement?{MARCH}")
    spent = page.get_by_role("region", name="Total spending")
    expect(total(page, "Total spending")).to_have_text("SGD 1,045.00")
    # All of it is an operating expense: the one upper level is open. The rent is more than half; each of the
    # three others is under a twentieth, so they stand together.
    heading = spent.get_by_role("button", name="Operating expenses")
    expect(heading).to_contain_text("SGD 1,045.00")
    expect(heading).to_have_attribute("aria-expanded", "true")
    expect(spent.get_by_role("listitem")).to_have_count(3)
    expect(spent).to_contain_text("HousingSGD 1,000.00")
    other = spent.get_by_role("button", name="3 other items")
    expect(other).to_contain_text("SGD 45.00")
    expect(spent).not_to_contain_text("Groceries")
    other.click()
    for name, amount in (("Groceries", "20.00"), ("Dining", "15.00"), ("Fees", "10.00")):
        expect(spent.get_by_role("button", name=name)).to_contain_text(f"SGD {amount}")
    expect(page.get_by_text("Savings rate 65%")).to_be_visible()
    download = page.get_by_role("link", name="Download CSV")
    expect(download).to_have_attribute("href", re.compile("start_date=2026-03-01&end_date=2026-03-31"))
    page.set_viewport_size(PHONE)
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-37")
def test_a_person_leaves_what_cannot_be_had_out_of_the_reports(page, work, model):  # noqa: F811
    book(page, work, model)
    go(page, "Other assets")
    type_value(page, "Restricted stock units (restricted)", "Pelican grant", "2026-01-15", "625")

    page.goto(f"/balance-sheet?{MARCH}")
    assets = page.get_by_role("region", name="Total assets")
    switch = page.get_by_label("Include restricted and illiquid assets")
    expect(switch).to_be_checked()
    expect(total(page, "Total assets")).to_have_text("SGD 3,715.00")
    switch.click()
    expect(switch).not_to_be_checked()
    expect(total(page, "Total assets")).to_have_text("SGD 3,090.00")
    expect(assets).not_to_contain_text("Pelican grant")
    expect(page.get_by_text("✓ Assets")).to_be_visible()
    left = page.get_by_role("note", name="Left out")
    expect(left.get_by_role("listitem")).to_have_text(["Restricted compensation SGD 625.00"])
    href = re.compile("include_restricted=false")
    expect(page.get_by_role("link", name="Download CSV")).to_have_attribute("href", href)
    page.reload()  # the address holds the choice
    expect(switch).not_to_be_checked()
    # And on the allocation of the portfolio, which has a switch of its own.
    go(page, "Portfolio")
    allocation = page.get_by_role("region", name="Allocation", exact=True)
    expect(allocation.get_by_role("note", name="Left out")).to_have_count(0)
    allocation.get_by_label("Include restricted and illiquid").click()
    expect(allocation.get_by_role("note", name="Left out")).to_contain_text("Restricted compensation SGD 625.00")
    assert_no_sideways_scroll(page)


def bar_dots(page) -> int:  # noqa: F811
    """How many dots of the PDF of the page have the color of the first bars of a chart."""
    pdf = pypdfium2.PdfDocument(page.pdf(format="A4"))
    colors = (sheet.render().to_pil().convert("RGB").getcolors(maxcolors=1_000_000) for sheet in pdf)
    return sum(count for of in colors for count, color in of if color == (37, 125, 224))


def printed(page) -> str:  # noqa: F811
    """The words of the PDF that the browser makes of the page."""
    pdf = pypdfium2.PdfDocument(page.pdf(format="A4"))
    return " ".join(" ".join(sheet.get_textpage().get_text_range() for sheet in pdf).split())


@pytest.mark.uc("UC-46")
def test_a_person_prints_a_package_or_saves_it_as_pdf(page, work, model):  # noqa: F811
    book(page, work, model)
    page.goto(f"/reports?report=packages&{MARCH}")
    page.get_by_role("button", name="Freeze Mar 1, 2026").click()
    page.get_by_role("list", name="Packages", exact=True).get_by_role("link").click()
    package = page.get_by_role("article", name="Frozen package")
    expect(package).to_be_visible()
    page.evaluate("window.print = () => { window.asked = true }")
    package.get_by_role("button", name="Print / Save as PDF").click()
    assert page.evaluate("window.asked")

    words = printed(page)
    parts = ("Mar 1, 2026 to Mar 31, 2026", "Balance sheet", "Income statement", "SGD 3,000.00")
    for part in (*parts, "Investment performance", "Realized gain in the period"):
        assert part in words, part
    # The sources of a line, shut on the screen, are open on paper.
    appendix = package.get_by_role("region", name="Traceability appendix")
    sources = appendix.get_by_role("list", name="Sources of Expense - Fees")
    expect(sources.first).to_be_hidden()
    assert "everyday.csv" in words and "SERVICE CHARGE" in words
    appendix.get_by_role("button", name="Expense - Fees").first.click()
    expect(sources.first).to_contain_text("everyday.csv")
    expect(sources.first).to_contain_text("SERVICE CHARGE")
    # The paper holds the package alone: no menu, no choice of period, no button.
    for part in ("Sign out", "Custom", "Freeze Mar", "Download ZIP", "Print / Save as PDF", "owner@example.com"):
        assert part not in words, part
    # Dark letters on paper, whatever the theme of the screen.
    page.evaluate("document.documentElement.dataset.theme = 'dark'")
    page.emulate_media(media="print")
    assert page.evaluate("getComputedStyle(document.body).color") == "rgb(9, 9, 11)"


@pytest.mark.uc("UC-28")
def test_a_person_sees_the_money_that_is_on_its_way_at_the_end_of_a_month(page, work, model):  # noqa: F811
    a_model_of_the_transfer(model)
    work(**model.settings)
    sign_up(page)
    drop(page, TRANSFER)
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(2, timeout=120_000)

    assets = page.get_by_role("region", name="Total assets")
    page.goto("/balance-sheet?start=2026-01-01&end=2026-01-31")
    expect(assets.get_by_role("button", name=re.compile("In transit"))).to_contain_text("SGD 500.00")
    expect(total(page, "Total assets")).to_have_text("SGD 1,200.00")
    page.goto("/balance-sheet?start=2026-02-01&end=2026-02-28")
    expect(total(page, "Total assets")).to_have_text("SGD 1,200.00")
    expect(assets).not_to_contain_text("In transit")


@pytest.mark.uc("UC-31", "UC-41", "UC-46")
def test_a_person_reads_in_words_what_is_open_and_owed(page, work, model):  # noqa: F811
    said = {"SALARY ACME": "SALARY", "SERVICE CHARGE": "FEES"}
    model.judges = lambda payers: [
        {"index": of["index"], "category": said.get(of["text"], "TO_CONFIRM"), "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    work(**model.settings)
    sign_up(page)
    drop(page, {"first.csv": FIRST_ACCOUNT, "second.csv": SECOND_ACCOUNT})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(2, timeout=120_000)

    # The tab of the page of a file has the name of the file.
    files.get_by_role("link", name="second.csv", exact=True).click()
    expect(page.get_by_role("navigation", name="Open tabs").get_by_role("link", name="second.csv")).to_be_visible()

    go(page, "Other assets")
    type_value(page, "Mortgage balance (owed)", "Flat loan", "2026-03-15", "300000")

    # A debt stands among what is owed.
    page.goto("/balance-sheet?start=2026-04-01&end=2026-04-30")
    owed = page.get_by_role("region", name="Total liabilities")
    expect(owed).to_contain_text("Flat loan")
    expect(owed).not_to_contain_text("0888")

    # A grade of A does not say that nothing is open.
    page.goto("/reports?report=quality&end=2026-04-30")
    expect(page.get_by_text("Grade A")).to_be_visible()
    expect(page.get_by_text("The books are good, with something open.")).to_be_visible()
    expect(page.get_by_text("nothing is open")).to_have_count(0)

    page.goto(f"/income-statement?{MARCH}")
    expect(page.get_by_role("region", name="Total spending")).to_contain_text("To confirm")

    page.goto(f"/cash-flow?{SPRING}")
    expect(page.get_by_text("The first balance of 0999 is after the start of this period")).to_be_visible()
    # The rows add up as they read: the first balance of 0999 stands beside the change in cash, not as a part of it.
    expect(page.get_by_role("region", name="Cash", exact=True).locator(":scope > div")).to_have_text(
        [
            re.compile(r"^Cash at the start\s*SGD\s100\.00$"),
            re.compile(r"^Opening balances of new accounts\s*\+SGD\s200\.00$"),
            re.compile(r"^Change in cash\s*\+SGD\s4,956\.00$"),
            re.compile(r"^Cash at the end\s*SGD\s5,256\.00$"),
        ]
    )

    # The bars of a chart are on paper too.
    page.goto(f"/reports?report=packages&{SPRING}")
    page.get_by_role("button", name="Freeze Mar 1, 2026").click()
    page.get_by_role("list", name="Packages", exact=True).get_by_role("link").click()
    expect(page.get_by_role("region", name="Monthly comparison")).to_be_visible()
    dots = bar_dots(page)
    assert dots > 1000, f"{dots} dots: the legend alone, or nothing"

    # On a phone the words beside the button that judges the payers again have room to be read.
    page.set_viewport_size(PHONE)
    page.goto("/todo")
    page.get_by_text("All payers", exact=False).click()
    words = page.get_by_role("status").filter(has_text="Have the model judge again")
    expect(words).to_be_visible()
    assert words.bounding_box()["width"] >= 200, words.bounding_box()
    assert_no_sideways_scroll(page)
