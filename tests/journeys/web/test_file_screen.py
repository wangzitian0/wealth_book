"""The page of one file in a browser: a person sees what each row is, and corrects it there."""

from playwright.sync_api import expect
from test_file_page import EVERYDAY, LAYOUT, SAVINGS, judges
from test_screens import drop, page, sign_up, web  # noqa: F401 (the fixtures of the browser journeys)


def open_file(page, name: str) -> None:  # noqa: F811
    listed = page.get_by_role("list", name="Files", exact=True)
    listed.get_by_role("link", name=name, exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text(name)


def files_in_the_books(page, files: dict[str, bytes]) -> None:  # noqa: F811
    drop(page, files)
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(len(files), timeout=120_000)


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
    first = page.get_by_label("Category of KOPI CORNER on Feb 5, 2026")
    second = page.get_by_label("Category of KOPI CORNER on Feb 9, 2026")
    expect(first).to_have_value("TO_CONFIRM")

    # One word on a payer holds for all its rows, at once.
    first.select_option("DINING")
    expect(second).to_have_value("DINING")
    expect(kopi.get_by_text("You said, for all from this payer")).to_have_count(2)
    page.get_by_label("Change one row only").check()
    second.select_option("GROCERIES")
    expect(kopi.get_by_text("You said, for this row")).to_have_count(1)
    expect(first).to_have_value("DINING")
    second.select_option("take back")
    expect(second).to_have_value("DINING")

    # The other side of a transfer is named, and leads to its file.
    moved = rows.filter(has_text="TRANSFER TO SAVINGS")
    moved.get_by_role("link", name="Between your own accounts: Invented Bank 5666, Feb 6, 2026").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("savings.csv")
    expect(page.get_by_role("link", name="Between your own accounts: Invented Bank 2333, Feb 6, 2026")).to_be_visible()

    # A row can be asked about.
    page.get_by_role("button", name="Ask about TRANSFER FROM EVERYDAY on Feb 6, 2026").click()
    expect(page).to_have_url("/chat")
