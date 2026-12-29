"""The open list in a browser: after an upload a person sees what no file says, the most money first."""

from playwright.sync_api import expect
from test_screens import drop, page, sign_up, web  # noqa: F401 (the fixtures of the browser journeys)
from test_to_confirm import FILES, a_model_of_these_files


def test_a_person_sees_what_is_open(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    rates.closes["USDSGD"] = "2"
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, FILES | {"broken.pdf": b"%PDF-1.4 and nothing more"})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(len(FILES), timeout=120_000)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="To confirm").click()
    open_points = page.get_by_role("list", name="To confirm").locator(":scope > li")
    # The file that could not be read, then by the money: 370, 60 dollars, 115, 40 and 10.
    expect(open_points).to_have_count(6)
    for place, words in enumerate(
        ["broken.pdf", "No file covers", "USD 60.00", "SGD 115.00", "SGD 40.00", "do not reach"]
    ):
        expect(open_points.nth(place)).to_contain_text(words)
    payer = open_points.filter(has_text="XK 4471")
    payer.get_by_text("The payments").click()
    expect(payer.get_by_role("list", name="Payments of XK 4471").get_by_role("listitem")).to_have_count(2)
