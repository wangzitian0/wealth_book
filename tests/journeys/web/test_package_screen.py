"""A report package in a browser: a person freezes a period and reads the income of the year up to its end, and the
stock that cannot be sold yet."""

import pytest
from playwright.sync_api import expect
from test_packages import SALARIED
from test_reports import LAYOUT
from test_screens import assert_no_sideways_scroll, drop, page, sign_up, web  # noqa: F401 (the journeys' fixtures)
from test_to_confirm import FILES, a_model_of_these_files
from test_values_screen import type_value


@pytest.mark.uc("UC-46")
def test_a_person_freezes_a_period_and_reads_the_income_of_the_year(page, work, model):  # noqa: F811
    said = {"SALARY": "SALARY", "DIVIDEND": "INVESTMENT_INCOME", "INTEREST": "INTEREST"}
    model.judges = lambda payers: [
        {"index": of["index"], "category": said[of["text"].split()[0]], "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    work(**model.settings)
    sign_up(page)
    drop(page, {"salaried.csv": SALARIED})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Other assets").click()
    type_value(page, "Restricted stock units (restricted)", "Pelican grant", "2026-01-15", "625")

    page.goto("/reports?report=packages&start=2026-01-01&end=2026-03-31")
    # The package of the period can be read before it is frozen: nothing is kept and nothing is downloaded.
    page.get_by_role("link", name="Preview", exact=True).click()
    preview = page.get_by_role("article", name="Package preview")
    expect(preview).to_contain_text("Jan 1, 2026 to Mar 31, 2026, not frozen")
    expect(preview.get_by_role("region", name="Annualized income schedule")).to_contain_text("SGD 5,075.00")
    expect(preview.get_by_role("link", name="Download")).to_have_count(0)
    expect(page.get_by_text("No package yet.")).to_be_visible()
    assert_no_sideways_scroll(page)
    page.get_by_role("button", name="Freeze Jan 1, 2026").click()
    page.get_by_role("list", name="Packages", exact=True).get_by_role("link").click()
    schedule = page.get_by_role("region", name="Annualized income schedule")
    expect(schedule).to_contain_text("The 365 days from Apr 1, 2025 to Mar 31, 2026.")
    expect(schedule).to_contain_text("SGD 5,000.00")  # the salary
    expect(schedule).to_contain_text("SGD 5,075.00")  # with the dividend and the interest
    expect(schedule.get_by_role("listitem").filter(has_text="Pelican grant")).to_contain_text("SGD 625.00")
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-41")
def test_a_person_reads_the_score_of_the_data_and_why_a_package_is_not_ready(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)  # one account is of dollars, and no rate for them is known
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, FILES)
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(len(FILES), timeout=120_000)

    # Two months have money that no row explains, and four of six payments say nothing.
    page.goto("/reports?report=quality&end=2026-03-31")
    expect(page.get_by_test_id("quality-score")).to_have_text("67 of 100")
    expect(page.get_by_text("Grade C")).to_be_visible()
    page.goto("/reports?report=packages&start=2026-01-01&end=2026-03-31")
    readiness = page.get_by_role("region", name="Readiness")
    for words in ("Blocked", "An exchange rate is missing", "No exchange rate for USD/SGD"):
        expect(readiness).to_contain_text(words)
