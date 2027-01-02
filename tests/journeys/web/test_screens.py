"""The web pages in a browser: the household signs in, drops its statements and reads its three reports.

The app, the worker and the stand-ins are those of the HTTP journeys. The pages are the ones that `next build` wrote
(`make web-check`), served as their image serves them. `CHROMIUM_PATH` names a browser other than the one that
`playwright install chromium` puts down.
"""

import os
import re
import subprocess
import time
from decimal import Decimal
from pathlib import Path

import household_books as books
import httpx
import pytest
from conftest import PASSWORD, ROOT, _own_port
from playwright.sync_api import Page, expect, sync_playwright
from test_files import PRINTED, locked_statement
from test_receipts import a_model_of_the_photos, photo, receipt
from test_reports import DOLLARS, HOME, a_model_of_both_accounts
from test_statements import FILES, reader, reading_of
from test_to_confirm import JANUARY, a_model_of_these_files

from common.testing.household_ledger import CASH_FLOW, INCOME_STATEMENT, balance_sheet_key, expected_reports

LEDGER = books.LEDGER
STATEMENTS = {f"{name}.pdf": content for name, content in FILES.items()} | books.CSV_FILES
PHONE = {"width": 390, "height": 844}


@pytest.fixture
def web(start, rates, model, tmp_path):
    """The web server in front of an app of its own. It gives the address of the pages."""
    server = ROOT / "frontend" / ".next" / "standalone" / "server.js"
    assert server.exists(), "the pages are not built: `make web-check`"
    api = start(**rates.settings, **model.settings)  # the app asks a model only for the chat
    port = _own_port()
    log = tmp_path / "web.log"
    env = {**os.environ, "API_URL": str(api.base_url), "HOSTNAME": "127.0.0.1", "PORT": str(port)}
    with log.open("wb") as output:
        process = subprocess.Popen(["node", str(server)], env=env, stdout=output, stderr=subprocess.STDOUT)
    address = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 30
    while True:
        try:
            httpx.get(f"{address}/login", trust_env=False)
            break
        except httpx.TransportError:
            assert process.poll() is None and time.monotonic() < deadline, f"no web server:\n{log.read_text()}"
            time.sleep(0.1)
    yield address
    process.terminate()
    process.wait(timeout=10)


def print_api_requests(context) -> None:
    """Print when each request to the API starts and ends. pytest shows it for a journey that fails: a page that was
    still waiting then names what for, as a `>` with no `<`."""
    began = time.monotonic()

    def say(mark, request) -> None:
        if "/api/" in request.url:
            print(f"{time.monotonic() - began:8.2f} {mark} {request.method} /api/{request.url.split('/api/', 1)[1]}")

    context.on("request", lambda request: say(">", request))
    context.on("requestfinished", lambda request: say("<", request))
    context.on("requestfailed", lambda request: say("x", request))


@pytest.fixture
def page(web):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        context = browser.new_context(base_url=web, locale="en-US")
        print_api_requests(context)
        yield context.new_page()
        browser.close()


def money(value: Decimal) -> str:
    """An amount of the base currency, as a page writes it."""
    return f"{'-' if value < 0 else ''}SGD {abs(value):,.2f}"


def assert_fields_stand_apart(form) -> None:
    """No field or button of a form lies over another one, and none reaches out of the form."""
    # What stands folded away is not shown, and lies over nothing.
    fields = form.locator("input, select, button").all()
    boxes = [each.bounding_box() for each in fields if each.is_visible()]
    frame = form.bounding_box()
    for at, one in enumerate(boxes):
        assert frame["x"] <= one["x"] and one["x"] + one["width"] <= frame["x"] + frame["width"], (one, frame)
        for other in boxes[at + 1 :]:
            beside = one["x"] + one["width"] <= other["x"] or other["x"] + other["width"] <= one["x"]
            below = one["y"] + one["height"] <= other["y"] or other["y"] + other["height"] <= one["y"]
            assert beside or below, f"{one} lies over {other}"


def assert_above_the_bar(page: Page, what) -> None:
    """On a phone: the navigation is one row of tabs at the bottom, and this lies above it."""
    bar, box = page.get_by_role("navigation", name="Main").bounding_box(), what.bounding_box()
    assert bar["height"] <= 60, f"the navigation is {bar['height']} high: more than one row"
    assert box["y"] + box["height"] <= bar["y"], f"{box} lies under the navigation, {bar}"


def sign_up(page: Page) -> None:
    served = page.goto("/").all_headers()
    assert "frame-ancestors 'none'" in served["content-security-policy"] and "x-powered-by" not in served
    assert (served["x-frame-options"], served["x-content-type-options"]) == ("DENY", "nosniff")
    assert served["referrer-policy"] == "same-origin"
    expect(page).to_have_url("/login")  # a visitor is sent to sign in
    page.get_by_role("button", name="I am new here").click()
    page.get_by_label("Email").fill("owner@example.com")
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Create account").click()
    expect(page).to_have_url("/files")


def bell(page: Page):
    """The way to what is to do, on every page, named with how much of it there is."""
    return page.get_by_role("link", name=re.compile(r"^\d+ items? to do$"))


def go(page: Page, name: str) -> None:
    """Open a screen as a person does: what is to do by the bell, the journal from Add, the others from the menu
    under More."""
    if name == "Journal":  # an advanced way to add a record
        page.get_by_role("navigation", name="Main").get_by_role("button", name="Add").click()
        page.get_by_role("dialog").get_by_role("button", name="Record one").click()
        page.get_by_role("button", name="Advanced: double-entry journal").click()
        expect(page).to_have_url("/journal")
        return
    if name == "To do":
        link = bell(page)
    else:
        menu = page.get_by_role("navigation", name="More")
        if not menu.is_visible():
            page.get_by_role("navigation", name="Main").get_by_role("link", name="More", exact=True).click()
        link = menu.get_by_role("link", name=name, exact=True)
    href = link.get_attribute("href")
    link.click()
    expect(page).to_have_url(href)


AREA = "Drop statement files here, or click to choose"


def payloads(files: dict[str, bytes]) -> list[dict]:
    return [{"name": name, "mimeType": "application/octet-stream", "buffer": data} for name, data in files.items()]


def drop(page: Page, files: dict[str, bytes]) -> None:
    """Drag the files onto the area and let them go. It fails where the area does not take a drop. The list of files has
    the area while it is empty; after that the files are sent from a page of their own, under Add."""
    area = page.get_by_text(AREA)
    expect(area.or_(page.locator("[data-record]").first).first).to_be_visible()
    if area.is_visible():
        area.drop({"files": payloads(files)})
        return
    page.get_by_role("navigation", name="Main").get_by_role("button", name="Add").click()
    page.get_by_role("dialog").get_by_role("button", name="Upload files").click()
    expect(page).to_have_url("/upload")
    area.drop({"files": payloads(files)})
    page.get_by_role("main").get_by_role("link", name="Files ›").click()
    expect(page).to_have_url("/files")


def booked(listed):
    """The files of the list that the books have. What one of them still asks, or by how much it is off, is its tag."""
    return listed.locator(", ".join(f'[data-status="{of}"]' for of in ("done", "gap", "ask")))


def preference(page: Page, row: str) -> None:
    """Open a row of the preferences: what changes it stands over the page."""
    page.get_by_role("button", name=re.compile(f"^{row}")).click()


def open_sheet(page: Page, name: str):
    """Open a file from the list of files: it stands over the list, with what can be done with it."""
    rows = page.get_by_role("list", name="Files", exact=True)
    rows.get_by_role("button", name=re.compile(f"^{re.escape(name)}")).click()
    return page.get_by_role("dialog").get_by_role("list", name="File", exact=True)


def close_sheet(page: Page) -> None:
    page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
    expect(page.get_by_role("dialog")).to_have_count(0)


def show(page: Page, **days: str) -> None:
    for label, value in days.items():
        page.get_by_label(label.replace("_", " "), exact=True).fill(value)
    page.get_by_role("button", name="Show").click()


def total(page: Page, label: str):
    """The amount of the line of a report that starts with these words: all of it, so that no sign goes unseen."""
    line = page.get_by_text(label, exact=True).and_(page.locator(":not(dt)"))  # the numbers at the top say it too
    return line.locator("..").locator(":scope > :last-child")


def pick(page: Page, within, label: str, category: str) -> None:
    """Choose a category out of the tree that the button of this name opens."""
    within.get_by_role("button", name=label, exact=True).click()
    sheet = page.get_by_role("dialog", name=label)
    sheet.get_by_role("button", name=category, exact=True).click()
    expect(sheet).to_have_count(0)


def from_line(page: Page, line, name: str) -> None:
    """Press what the menu of one line of a transaction holds."""
    line.get_by_role("button", name=re.compile("^Actions on the line ")).click()
    page.get_by_role("dialog", name=re.compile("^Actions on the line ")).get_by_role(
        "button", name=name, exact=True
    ).click()


def open_history(page: Page) -> None:
    """A transaction folds how it was settled and what was done with it: open that."""
    page.locator("summary", has_text="Settlement and history").click()


def from_menu(page: Page, name: str) -> None:
    """Press what the menu of a transaction holds."""
    page.get_by_role("button", name="More actions").click()
    page.get_by_role("dialog", name="More actions").get_by_role("button", name=name, exact=True).click()


def assert_no_sideways_scroll(page: Page) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), page.url


def assert_the_cash_flow(page: Page, truth: dict) -> None:
    """The cash flow statement: the cash at both ends, and a label that opens down to a transaction."""
    page.goto(f"/cash-flow?start={LEDGER.start.isoformat()}&end={LEDGER.end.isoformat()}")
    expect(total(page, "Cash at the start")).to_have_text(money(truth[CASH_FLOW, "beginning cash"]))
    expect(total(page, "Cash at the end")).to_have_text(money(truth[CASH_FLOW, "ending cash"]))
    by_label = page.get_by_role("region", name="By label")
    living = by_label.get_by_role("button", name=re.compile("Living"))
    expect(living).to_be_visible()
    if living.get_attribute("aria-expanded") == "false":
        living.click()
    expect(living).to_have_attribute("aria-expanded", "true")
    # Groceries are a small part of all the money: they stand with the other small ones under Living.
    by_label.get_by_role("button", name=re.compile("other items")).first.click()
    groceries = by_label.get_by_role("link", name=re.compile("Groceries"))
    groceries.click()
    expect(page).to_have_url(re.compile(r"/cash-flow/[0-9a-f-]+\?"))
    expect(groceries).to_have_attribute("aria-current", "true")
    # On a wide screen the page of a label stands beside the tree, with its transactions.
    movement = page.get_by_role("list", name="What it is made of").locator('a[href^="/transactions/"]').first
    expect(movement).to_be_visible()
    movement.click()
    expect(page).to_have_url(re.compile(r"/transactions/[0-9a-f-]+$"))
    expect(page.get_by_role("region", name="Category")).to_be_visible()


@pytest.mark.uc("UC-05", "UC-13")
def test_the_household_signs_in_drops_its_files_and_reads_its_reports(page, work, model, rates):
    model.sees = reader(reading_of)
    books.a_model_of_the_books(model)
    rates.closes["USDSGD"] = str(LEDGER.rates["USD"])
    work(**model.settings, **rates.settings)

    sign_up(page)
    expect(page.get_by_text("No files yet.")).to_be_visible()

    # Many files at once. One has a wrong type and one is there twice: each is named, and the others go through.
    name, content = next(iter(books.CSV_FILES.items()))
    drop(page, STATEMENTS | {"notes.txt": b"not a statement", "again.csv": content})
    sending = page.get_by_role("list", name="Files being sent")
    refused = sending.get_by_role("listitem")
    expect(refused).to_have_count(2, timeout=60_000)
    expect(refused.filter(has_text="notes.txt")).to_contain_text("Upload a PDF, CSV, PNG or JPEG file")
    expect(refused.filter(has_text="again.csv")).to_contain_text("This file is already uploaded")
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_role("listitem")).to_have_count(len(STATEMENTS))
    expect(booked(listed)).to_have_count(len(STATEMENTS), timeout=240_000)

    truth, last = expected_reports(LEDGER), LEDGER.end.isoformat()
    span = f"start={LEDGER.start.isoformat()}&end={last}"
    page.goto(f"/balance-sheet?{span}")
    sheet = balance_sheet_key(LEDGER.end)
    expect(total(page, "Total assets")).to_have_text(money(truth[sheet, "total assets"]))
    expect(total(page, "Total liabilities")).to_have_text(money(truth[sheet, "total liabilities"]))
    expect(page.get_by_text("✓ Assets")).to_be_visible()
    # What no file says is marked.
    expect(page.get_by_role("region", name="Total assets")).to_contain_text("To confirm")

    page.goto(f"/income-statement?{span}")
    expect(total(page, "Total income")).to_have_text(money(truth[INCOME_STATEMENT, "total income"]))
    expect(total(page, "Total spending")).to_have_text(money(truth[INCOME_STATEMENT, "total expenses"]))
    # What was earned less what was spent is the operating profit; the change of value and of the rates lies below it.
    profit = page.get_by_role("region", name="Operating profit", exact=True)
    expect(profit).to_contain_text(money(truth[INCOME_STATEMENT, "net income"]))
    expect(page.get_by_role("region", name="Net profit", exact=True)).to_be_visible()

    assert_the_cash_flow(page, truth)

    go(page, "Reports")
    expect(page.get_by_role("heading", level=1)).to_have_text("Reports")
    # The holdings are on Portfolio: an address of the report that is gone leads there, on its day.
    page.goto(f"/reports?report=holdings&end={last}")
    expect(page).to_have_url(f"/portfolio?end={last}")
    listed_there = page.get_by_role("region", name="Unrealized gain")
    for of in LEDGER.holdings(LEDGER.end):
        row = listed_there.get_by_role("listitem").filter(has_text=of.symbol)
        expect(row).to_contain_text(f"USD {of.market_value:,.2f}")
    held = LEDGER.to_base(LEDGER.balance("moomoo", LEDGER.end), "USD")
    expect(total(page, "Total value")).to_have_text(money(held))

    page.set_viewport_size(PHONE)
    statements = ("/balance-sheet", "/income-statement", "/cash-flow")
    for address in ("/files", "/", *statements, "/todo", "/portfolio"):
        page.goto(address)
        expect(page.get_by_role("status")).to_have_count(0)
        expect(page.get_by_role("heading", level=1)).to_be_visible()
        assert_no_sideways_scroll(page)

    # A phone signs out under More.
    page.goto("/more")
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url("/login")
    page.goto("/files")
    expect(page).to_have_url("/login")

    # Back again with the same account: a wrong password is said, the right one finds the books as they were.
    page.get_by_label("Email").fill("owner@example.com")
    page.get_by_label("Password").fill("not the password")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("alert").filter(has_text="Invalid email or password")).to_be_visible()
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in").click()
    expect(page).to_have_url("/files")
    expect(listed.get_by_role("listitem")).to_have_count(len(STATEMENTS))


def test_a_person_acts_on_a_file(page, work, model, rates):
    model.sees = lambda pictures: PRINTED  # what the locked statement prints
    books.a_model_of_the_books(model)
    work(**model.settings, **rates.settings)
    sign_up(page)

    # A click on the area where files are dropped chooses them instead.
    name, content = next(iter(books.CSV_FILES.items()))
    with page.expect_file_chooser() as chooser:
        page.get_by_text(AREA).click()
    chooser.value.set_files(payloads({name: content}))
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(1, timeout=120_000)
    # The list says what the file opens and closes with, and that its rows lead from the one to the other.
    detail = open_sheet(page, name)
    for words in ("Opening: SGD 900.00", "Closing: SGD 717.00", "Adds up"):
        expect(detail).to_contain_text(words)
    # Under it stands what was read, line by line.
    expect(page.get_by_role("dialog")).to_contain_text("PAYNOW TO HUI LING")

    def asked_again(holds) -> None:
        """Wait for the model to be asked: the list says "In the books" before a click too."""
        deadline = time.monotonic() + 120
        while not holds():
            assert time.monotonic() < deadline, "the file was not read again"
            page.wait_for_timeout(200)

    # Read again, it waits, is read and is in the books once more.
    asked = len(model.prompts)
    detail.get_by_role("button", name=f"Read {name} again").click()
    asked_again(lambda: len(model.prompts) > asked)
    expect(detail.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)
    close_sheet(page)
    expect(listed.get_by_role("listitem")).to_have_count(1)

    # A locked PDF asks for its password. A wrong one is said, the right one gets the file into the books.
    locked = locked_statement("s3same open")
    drop(page, {"locked.pdf": locked})
    expect(listed.locator('[data-status="ask"]').filter(has_text="locked.pdf")).to_have_count(
        1, timeout=120_000
    )  # read, found locked
    detail = open_sheet(page, "locked.pdf")
    password = detail.get_by_label("Password of locked.pdf")
    expect(password).to_be_visible()
    # The original of a file that is not read opens too, and its own page says why.
    expect(detail.get_by_role("link", name="Open the original of locked.pdf")).to_have_attribute("target", "_blank")
    with page.expect_download() as original:
        detail.get_by_role("link", name="Download locked.pdf").click()
    assert Path(original.value.path()).read_bytes() == locked
    detail.get_by_role("link", name="locked.pdf", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("locked.pdf")
    expect(page.get_by_role("main")).to_contain_text("This PDF is locked with a password.")
    page.get_by_role("link", name="All files").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Files")
    detail = open_sheet(page, "locked.pdf")
    password = detail.get_by_label("Password of locked.pdf")
    password.fill("not it")
    detail.get_by_role("button", name="Open").click()
    refused = detail.get_by_role("listitem").filter(has_text="locked.pdf").get_by_role("alert")  # by its field
    expect(refused).to_have_text("That password does not open this file.")
    password.fill("s3same open")
    detail.get_by_role("button", name="Open").click()
    expect(detail.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)
    close_sheet(page)
    expect(booked(listed)).to_have_count(2)

    # The page of a file says what was read from it: whose it is, its days, its balances and its rows. An entry of the
    # journal leads there.
    nav = page.get_by_role("navigation", name="Main")
    page.goto("/transactions?month=all")
    page.get_by_role("link", name="PAYNOW TO HUI LING").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("PAYNOW TO HUI LING")
    page.get_by_role("region", name="Original records").get_by_role("link", name=name).click()
    # The statement stands over the page with the line marked, and leads on to the page of the file.
    sheet = page.get_by_role("dialog")
    expect(sheet.locator('li[aria-current="true"]')).to_contain_text("PAYNOW TO HUI LING")
    sheet.get_by_role("link", name="The file's page").click()
    expect(page.get_by_role("heading", level=1)).to_have_text(name)
    expect(nav.get_by_role("link", name="More")).to_have_attribute("aria-current", "page")
    found = page.get_by_role("region").filter(has=page.get_by_role("list", name="Rows"))
    expect(found).to_contain_text("Jan 1, 2026 – Feb 1, 2026")
    expect(found).to_contain_text("Opening balanceSGD 900.00 on Jan 1, 2026")
    expect(found).to_contain_text("Closing balanceSGD 717.00 on Feb 1, 2026")
    expect(found).to_contain_text("The rows reach the printed closing balance in SGD.")
    rows = found.get_by_role("list", name="Rows").get_by_role("listitem")
    expect(rows).to_have_count(3)
    expect(rows.last).to_contain_text("Out SGD 120.00")
    wide = page.viewport_size
    page.set_viewport_size(PHONE)
    assert_no_sideways_scroll(page)
    page.set_viewport_size(wide)
    go(page, "Files")

    # A person says which account a file is of and reads it again with that.
    detail = open_sheet(page, name)
    detail.get_by_text("Read with a hint").click()
    account = detail.get_by_label(f"Account of {name}")
    account.select_option(index=2)  # an own account, after the two choices that name none
    detail.get_by_label(f"Note on {name}").fill("The dates are written day first.")
    detail.get_by_role("form", name=f"Hint on {name}").get_by_role("button", name="Read with this hint").click()
    asked_again(lambda: any("written day first" in prompt for prompt in model.prompts))
    expect(detail.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    # A file is deleted only when the person confirms it.
    page.once("dialog", lambda dialog: dialog.dismiss())
    detail.get_by_role("button", name=f"Delete {name}").click()
    close_sheet(page)
    expect(listed.get_by_role("listitem")).to_have_count(2)
    for file in (name, "locked.pdf"):
        detail = open_sheet(page, file)
        page.once("dialog", lambda dialog: dialog.accept())
        detail.get_by_role("button", name=f"Delete {file}").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
    expect(page.get_by_text("No files yet.")).to_be_visible()


@pytest.mark.uc("UC-02")
def test_a_person_chooses_the_base_currency_of_their_reports(page, work, model, rates):
    a_model_of_both_accounts(model)
    rates.closes |= {"USDSGD": "1.25", "SGDUSD": "0.8"}
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"dollars.csv": DOLLARS, "home.csv": HOME})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(2, timeout=120_000)

    january = "start=2026-01-01&end=2026-01-31"
    page.goto(f"/balance-sheet?{january}")
    expect(total(page, "Total assets")).to_have_text("SGD 1,725.00")

    # One view in another currency: the books stay as they are.
    page.get_by_label("Read in").select_option("USD")
    expect(total(page, "Total assets")).to_have_text("USD 1,380.00")
    page.reload()  # the address holds the choice
    expect(total(page, "Total assets")).to_have_text("USD 1,380.00")
    with page.expect_download() as download:
        page.get_by_role("link", name="Download CSV").click()
    assert download.value.suggested_filename == "balance-sheet-2026-01-31-USD.csv"
    assert "Total assets,1380" in Path(download.value.path()).read_text()
    page.get_by_label("Read in").select_option("SGD")
    expect(total(page, "Total assets")).to_have_text("SGD 1,725.00")

    # Whether a package of the period would be ready, and what is open, is said before it is frozen.
    page.goto(f"/reports?report=packages&{january}")
    expect(page.get_by_role("region", name="Readiness")).to_contain_text("Nothing is open.")
    page.get_by_role("button", name="Freeze").click()
    frozen = page.get_by_role("article", name="Frozen package")
    expect(frozen).to_contain_text("in SGD. Data quality then")
    expect(frozen.get_by_role("region", name="Readiness")).to_contain_text("Ready")
    expect(frozen.get_by_role("region", name="Notes and disclosures")).to_contain_text("not a regulated filing")

    go(page, "Preferences")
    preference(page, "Base currency")
    currency = page.get_by_role("textbox", name="Base currency")
    expect(currency).to_have_value("SGD")
    currency.fill("xxq")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("alert").filter(has_text="That is not a currency code.")).to_be_visible()
    currency.fill("usd")
    unprinted = page.get_by_label("Currency of statements that print none")
    expect(unprinted).to_have_value("")
    unprinted.fill("hkd")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("Saved. Your reports are in USD.")).to_be_visible()
    page.reload()
    preference(page, "Base currency")
    expect(unprinted).to_have_value("HKD")

    page.goto(f"/balance-sheet?{january}")
    expect(total(page, "Total assets")).to_have_text("USD 1,380.00")
    expect(page.get_by_text("✓ Assets")).to_be_visible()

    page.goto("/settings")
    preference(page, "AI")
    budget = page.get_by_label("Tokens for the pictures of one upload")
    expect(budget).to_have_value("150000")
    budget.fill("500,000")  # grouped in threes, as every box of an amount takes it
    page.get_by_role("button", name="Save AI settings").click()
    expect(page.get_by_text("Saved your AI settings.")).to_be_visible()
    page.reload()
    preference(page, "AI")
    expect(budget).to_have_value("500000")
    budget.fill("0")
    classify = page.get_by_label("Enable AI classification")
    expect(classify).to_be_checked()
    classify.uncheck()
    page.get_by_role("button", name="Save AI settings").click()
    expect(page.get_by_text("Saved your AI settings.")).to_be_visible()

    page.set_viewport_size(PHONE)
    page.goto("/settings")
    preference(page, "AI")
    expect(page.get_by_label("Tokens for the pictures of one upload")).to_have_value("0")
    expect(page.get_by_label("Enable AI classification")).not_to_be_checked()
    assert_no_sideways_scroll(page)
    page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
    preference(page, "Base currency")
    expect(page.get_by_role("textbox", name="Base currency")).to_have_value("USD")
    page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()

    # The theme is light, whatever the device says, until the person chooses the dark one, and the choice holds.
    ground, light, dark = page.locator("body"), "rgb(242, 243, 245)", "rgb(13, 19, 32)"
    page.emulate_media(color_scheme="dark")
    expect(ground).to_have_css("background-color", light)
    page.get_by_role("button", name="Dark mode").click()
    expect(ground).to_have_css("background-color", dark)
    page.reload()
    expect(ground).to_have_css("background-color", dark)
    page.get_by_role("button", name="Light mode").click()
    page.reload()
    expect(page.get_by_role("button", name="Dark mode")).to_be_visible()
    expect(ground).to_have_css("background-color", light)

    # A phone can put the app on its home screen: what it reads for that is there.
    manifest = page.request.get(page.locator('link[rel="manifest"]').get_attribute("href")).json()
    assert (manifest["name"], manifest["display"], manifest["start_url"]) == ("wealth_book", "standalone", "/")
    assert {"192x192", "512x512"} <= {icon["sizes"] for icon in manifest["icons"]}
    for icon in manifest["icons"]:
        served = page.request.get(icon["src"])
        assert (served.status, served.headers["content-type"]) == (200, icon["type"]), icon["src"]
    assert page.request.get(page.locator('link[rel="apple-touch-icon"]').get_attribute("href")).ok


@pytest.mark.uc("UC-12")
def test_a_person_takes_pictures_of_a_receipt_and_of_a_screen_on_a_phone(page, work, model):
    screen = {
        "institution": "Sample Bank",
        "accounts": [
            {
                "account_number": "4821",
                "currency": "SGD",
                "transactions": [
                    {"date": "2026-01-23", "description": "GREENLEAF MARKET", "amount": "42.10", "direction": "OUT"}
                ],
            }
        ],
    }
    a_model_of_the_photos(model, {300: receipt("LANTERN NOODLE HOUSE", "2026-01-19", "19.00"), 310: screen})
    work(**model.settings)
    page.set_viewport_size(PHONE)
    sign_up(page)

    listed = page.get_by_role("list", name="Files", exact=True)
    for taken, width in enumerate((300, 310), start=1):
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name="Take a picture").click()
        assert chooser.value.element.get_attribute("capture") == "environment"  # the camera opens, not the files
        chooser.value.set_files({"name": f"photo-{taken}.png", "mimeType": "image/png", "buffer": photo(width)})
        expect(booked(listed)).to_have_count(taken, timeout=120_000)
    assert_no_sideways_scroll(page)

    # The receipt waits until the person says which account paid it: the reports hold the screen alone.
    page.goto("/income-statement?start=2026-01-01&end=2026-01-31")
    expect(total(page, "Total spending")).to_have_text("SGD 42.10")
    expect(page.get_by_text("Groceries")).to_be_visible()

    # The to-do list asks, and the page of the transaction does: it was cash.
    page.goto("/todo")
    point = page.get_by_role("list", name="To do", exact=True).get_by_role("listitem")
    receipt_to_do = point.filter(has_text="LANTERN NOODLE HOUSE")
    receipt_to_do.get_by_role("button", name="Answer").click()
    expect(receipt_to_do.get_by_label("Account that paid")).to_contain_text("Cash")
    page.goto("/transactions?month=all")
    page.get_by_role("link", name="LANTERN NOODLE HOUSE").click()
    asked = page.get_by_role("region", name="Waiting for your answer")
    expect(asked).to_contain_text("Nobody has said which account paid")
    asked.get_by_label("Account that paid LANTERN NOODLE HOUSE").select_option("Cash")
    expect(asked).to_have_count(0, timeout=60_000)
    assert_no_sideways_scroll(page)

    page.goto("/income-statement?start=2026-01-01&end=2026-01-31")
    expect(total(page, "Total spending")).to_have_text("SGD 61.10")
    expect(page.get_by_text("Dining")).to_be_visible()

    page.goto("/balance-sheet?start=2026-01-01&end=2026-01-31")
    assets = page.get_by_role("region", name="Total assets")
    expect(assets).to_contain_text("Sample Bank 4821")
    cash = assets.get_by_role("link", name=re.compile("^Cash (?!and )"))  # the account, not the group it stands in
    expect(cash).to_contain_text("Balance unknown")  # nothing says what it held, so it is not below zero
    assert_no_sideways_scroll(page)

    # The way to type it leads to the form itself, in sight, with the account that is asked about first.
    page.get_by_role("link", name="Type a balance").click()
    form = page.get_by_role("form", name="Opening balances")
    expect(form.get_by_label("Date")).to_be_focused()
    expect(form.get_by_label("Date")).to_be_in_viewport(ratio=1)
    expect(form.get_by_role("listitem").first).to_contain_text("Cash")
    expect(form.get_by_role("listitem").first).to_be_in_viewport(ratio=1)
    assert_no_sideways_scroll(page)

    # Home says what came from there on a line of its own, not as assets added, and a fall is not shown as a gain.
    # The books begin on the day of the receipt, so the change is counted from the end of that day: 42.10 of it.
    page.goto("/?start=2026-01-01&end=2026-01-31")
    card = page.get_by_role("region", name="Balance sheet")
    expect(card).to_contain_text("Accounts with an unknown balance: +SGD 42.10")
    expect(card).not_to_contain_text("Assets added later")
    expect(card.get_by_text("since the start")).to_have_text("-SGD 42.10 since the start")
    expect(card.get_by_text("since the start")).to_have_class("text-status-error")
    assert_no_sideways_scroll(page)


# What Chromium sends a page that it can install, which a browser without a window never does.
OFFER = """() => {
    const offer = new Event("beforeinstallprompt", { cancelable: true });
    offer.prompt = async () => { window.prompted = true };
    offer.userChoice = Promise.resolve({ outcome: "accepted" });
    window.dispatchEvent(offer);
    return offer.defaultPrevented;
}"""
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Version/18.0 Mobile/15E148 Safari/604.1"
)


def test_the_app_offers_to_be_installed_until_the_person_says_no(page):
    sign_up(page)
    offered = page.get_by_role("region", name="Install app")
    expect(page.get_by_role("heading", level=1)).to_have_text("Files")
    expect(offered).to_have_count(0)  # nothing to offer yet

    assert page.evaluate(OFFER), "the browser shows its own offer beside that of the app"
    expect(offered).to_contain_text("Install wealth_book")
    offered.get_by_role("button", name="Install", exact=True).click()
    expect(offered).to_have_count(0)
    assert page.evaluate("window.prompted")

    # Turned down, it stays away for a week, also after a reload.
    page.reload()
    expect(page.get_by_role("heading", level=1)).to_have_text("Files")
    page.evaluate(OFFER)
    offered.get_by_role("button", name="Not now").click()
    expect(offered).to_have_count(0)
    page.reload()
    expect(page.get_by_role("heading", level=1)).to_have_text("Files")
    assert page.evaluate(OFFER), "the page caught the offer, so that it stays away is the app's choice"
    expect(offered).to_have_count(0)
    page.evaluate("localStorage.setItem('install-dismissed-at', String(Date.now() - 8 * 24 * 3600 * 1000))")
    page.reload()
    expect(page.get_by_role("heading", level=1)).to_have_text("Files")
    page.evaluate(OFFER)
    expect(offered).to_be_visible()
    page.evaluate("localStorage.clear()")

    # An iPhone makes no offer: the app says how it is done there, unless it is already opened from the home screen.
    signed_in, browser = page.context.storage_state(), page.context.browser
    phone = browser.new_context(base_url=page.url, storage_state=signed_in, user_agent=IPHONE, viewport=PHONE)
    screen = phone.new_page()
    screen.goto("/files")
    hint = screen.get_by_role("region", name="Install app")
    expect(hint).to_contain_text("Add wealth_book to the home screen")
    expect(hint).to_contain_text("Open Share, then choose Add to Home Screen.")
    expect(hint.get_by_role("button", name="Install", exact=True)).to_have_count(0)
    assert_no_sideways_scroll(screen)
    screen.add_init_script("Object.defineProperty(navigator, 'standalone', { value: true })")
    screen.reload()
    expect(screen.get_by_role("heading", level=1)).to_have_text("Files")
    expect(hint).to_have_count(0)
    phone.close()


def test_a_person_adds_things_from_any_page(page, work, model, rates):
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    nav = page.get_by_role("navigation", name="Main")
    add, sheet = nav.get_by_role("button", name="Add"), page.get_by_role("dialog")
    bell(page).click()

    # A file: the sheet leads to the page that takes it, and that one to the files.
    add.click()
    sheet.get_by_role("button", name="Upload files").click()
    expect(page).to_have_url("/upload")
    with page.expect_file_chooser() as chooser:
        page.get_by_text(AREA).click()
    chooser.value.set_files(payloads({"january.csv": JANUARY, "notes.txt": b"not a statement"}))
    # One that is refused stays with its reason; the others are sent.
    expect(page.get_by_role("list", name="Files being sent")).to_contain_text("Upload a PDF, CSV, PNG or JPEG file")
    page.get_by_role("main").get_by_role("link", name="Files ›").click()
    expect(page).to_have_url("/files")
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(1, timeout=120_000)

    # On a phone the button stands in the row of tabs. A record lands on its transaction, which offers another one.
    page.set_viewport_size(PHONE)
    nav.get_by_role("link", name="Chat").click()
    assert_above_the_bar(page, page.get_by_role("button", name="Ask", exact=True))
    add.click()
    sheet.get_by_role("button", name="Record one").click()
    form = sheet.get_by_role("form", name="Record one")
    form.get_by_label("Date").fill("2026-02-03")
    form.get_by_label("Amount").fill("25")
    form.get_by_role("group", name="Account").get_by_role("button", name="2333 (SGD)").click()
    form.get_by_text("More details").click()
    form.get_by_label("Payee").fill("Cash to a friend")
    form.get_by_role("button", name="Record", exact=True).click()
    expect(page).to_have_url(re.compile(r"/transactions/[0-9a-f-]+\?recorded=1$"))
    expect(sheet).to_have_count(0)
    done = page.get_by_role("main").get_by_role("status").filter(has_text="Recorded.")
    assert_no_sideways_scroll(page)
    done.get_by_role("button", name="Record another").click()
    expect(sheet.get_by_role("form", name="Record one")).to_be_visible()
    page.keyboard.press("Escape")
    expect(sheet).to_have_count(0)

    # A car that the account paid, a flat that was owned before, and shares had already: one form, the kind first.
    def add_asset(kind: str, name: str, price: str, day: str, paid_from: str | None = None) -> None:
        add.click()
        sheet.get_by_role("button", name="Add an asset").click()
        sheet.get_by_role("group", name="Kind").get_by_role("button", name=kind, exact=True).click()
        form = sheet.get_by_role("form", name="Add an asset")
        form.get_by_label("Symbol or name" if kind == "Stock" else "Name").fill(name)
        form.get_by_label("Price of one" if kind == "Stock" else "Value now").fill(price)
        form.get_by_label("Date").fill(day)
        if paid_from:
            form.get_by_text("More details").click()
            form.get_by_role("group", name="Paid from").get_by_role("button", name=paid_from).click()
        assert_no_sideways_scroll(page)
        form.get_by_role("button", name="Add", exact=True).click()

    add_asset("Car", "Old sedan", "40,000", "2026-02-03", paid_from="2333")
    # Each lands on the page of what was added.
    expect(page.get_by_role("heading", level=1)).to_have_text("Old sedan")
    add_asset("Property", "Shore house", "500,000", "2020-03-01")
    expect(sheet).to_have_count(0)
    expect(page.get_by_role("heading", level=1)).to_have_text("Shore house")
    expect(page.get_by_role("region", name="Value", exact=True)).to_contain_text("SGD 500,000.00")
    page.goto("/assets")
    cars = page.get_by_role("region", name="Car")
    expect(cars.get_by_role("link", name=re.compile("Old sedan"))).to_contain_text("SGD 40,000.00")

    add_asset("Stock", "qzx", "100", "2026-01-05")
    expect(page.get_by_role("region", name="Records")).to_contain_text("Bought 1 units at SGD 100")

    page.goto("/journal")
    expect(page.get_by_role("listitem", name="Cash to a friend")).to_contain_text("SGD 25.00")


def test_a_wide_screen_keeps_the_pages_that_were_opened_and_folds_its_sidebar(page):
    sign_up(page)
    nav = page.get_by_role("navigation", name="Main")
    opened = page.get_by_role("navigation", name="Open tabs")
    for label in ("To do", "Journal"):
        go(page, label)
        expect(page.get_by_role("heading", level=1)).to_have_text(label)
    nav.get_by_role("link", name="Home").click()  # home has no tab
    expect(page.get_by_role("heading", level=1)).to_have_text("Home")
    expect(opened.get_by_role("link")).to_have_text(["Files", "To do", "Journal"])
    opened.get_by_role("link", name="Journal").click()
    expect(opened.get_by_role("link", name="Journal")).to_have_attribute("aria-current", "page")
    opened.get_by_role("link", name="Journal").press("ArrowRight")  # from the last one round to the first
    expect(page).to_have_url("/files")

    # The tabs are there after a reload, and one is closed.
    page.reload()
    expect(opened.get_by_role("link")).to_have_text(["Files", "To do", "Journal"])
    opened.get_by_role("button", name="Close To do tab").click()
    expect(opened.get_by_role("link")).to_have_text(["Files", "Journal"])
    expect(page).to_have_url("/files")

    # The sidebar folds to its icons, the page takes the room, and every link keeps its name.
    main = page.get_by_role("main")
    wide, room = nav.bounding_box()["width"], main.bounding_box()["x"]
    page.get_by_role("button", name="Collapse sidebar").click()
    expect(page.get_by_role("button", name="Expand sidebar")).to_be_visible()
    assert nav.bounding_box()["width"] < wide / 2 and main.bounding_box()["x"] < room
    go(page, "Accounts")
    expect(page.get_by_role("heading", level=1)).to_have_text("Accounts")
    assert_no_sideways_scroll(page)
    page.get_by_role("button", name="Expand sidebar").click()
    assert nav.bounding_box()["width"] == wide

    # A phone has neither. The theme and the way out are not in its header: they are under More.
    page.set_viewport_size(PHONE)
    expect(opened).to_be_hidden()
    expect(page.get_by_role("button", name="Collapse sidebar")).to_be_hidden()
    expect(page.get_by_role("button", name="Sign out")).to_be_hidden()
    assert_no_sideways_scroll(page)
    page.get_by_role("link", name="More").click()

    # The next person at this browser finds no tabs of this one.
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url("/login")
    assert page.evaluate("localStorage.getItem('open-tabs')") is None


def test_the_pages_are_in_the_language_that_is_chosen(page):
    """A person picks Chinese on the sign-in page, and the pages stay so until English is picked again."""
    page.goto("/login")
    page.get_by_role("button", name="中文").click()
    expect(page.locator("html")).to_have_attribute("lang", "zh-CN")
    page.get_by_role("button", name="我是新用户").click()
    page.get_by_label("邮箱").fill("owner@example.com")
    page.get_by_label("密码").fill(PASSWORD)
    page.get_by_role("button", name="创建账号").click()
    expect(page).to_have_url("/files")
    page.goto("/")
    expect(page.get_by_role("link", name="首页").first).to_be_visible()
    assert_no_sideways_scroll(page)
    page.goto("/settings")
    expect(page.get_by_role("heading", name="偏好")).to_be_visible()
    preference(page, "语言")
    page.get_by_role("button", name="English").click()
    expect(page.get_by_role("heading", name="Preferences")).to_be_visible()
    expect(page.locator("html")).to_have_attribute("lang", "en")
