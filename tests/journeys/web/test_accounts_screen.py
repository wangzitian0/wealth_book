"""The accounts in a browser: a person adds one, sorts a file's account under it, types what it held before its
files, and deletes what they added."""

import pytest
from playwright.sync_api import expect
from test_screens import PHONE, assert_no_sideways_scroll, drop, page, sign_up, web  # noqa: F401
from test_to_confirm import JANUARY, a_model_of_these_files


@pytest.mark.uc("UC-03", "UC-04")
def test_a_person_adds_accounts_and_sorts_one_under_another(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"january.csv": JANUARY})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Accounts").click()
    assets = page.get_by_role("region", name="Assets")
    expect(assets.get_by_role("listitem", name="2333")).to_contain_text("SGD 1,870.00")
    form = page.get_by_role("form", name="New account")
    form.get_by_label("Name").fill("Savings")
    form.get_by_role("button", name="Add account").click()
    expect(assets.get_by_role("listitem", name="Savings")).to_be_visible()
    form.get_by_label("Name").fill("Rainy day jar")
    form.get_by_label("What is this account?").select_option("bank")
    form.get_by_label("Part of").select_option(label="Savings (SGD)")
    form.get_by_role("button", name="Add account").click()
    jar = assets.get_by_role("listitem", name="Rainy day jar")
    expect(jar).to_contain_text("SGD 0.00")

    assets.get_by_role("button", name="Edit 2333").click()
    edit = page.get_by_role("form", name="Edit 2333")
    edit.get_by_label("Name").fill("Everyday")
    edit.get_by_label("Part of").select_option(label="Savings (SGD)")
    edit.get_by_role("button", name="Save").click()
    everyday = assets.get_by_role("listitem", name="Everyday")
    expect(everyday).to_contain_text("SGD 1,870.00")
    assets.get_by_role("button", name="Opening balance of Everyday").click()
    before = page.get_by_role("form", name="Opening balance of Everyday")
    before.get_by_label("Date").fill("2025-12-15")
    before.get_by_label("Amount in SGD").fill("400")
    before.get_by_role("button", name="Record").click()
    expect(before).to_have_count(0)
    page.set_viewport_size(PHONE)
    assert_no_sideways_scroll(page)

    page.once("dialog", lambda dialog: dialog.accept())
    jar.get_by_role("button", name="Delete Rainy day jar").click()
    expect(jar).to_have_count(0)
    page.goto("/?report=balance-sheet&end=2026-01-31")
    held = page.get_by_role("region", name="Assets")
    expect(held.get_by_role("listitem").filter(has_text="Savings")).to_contain_text("SGD 0.00")
    expect(held.get_by_role("listitem").filter(has_text="Everyday")).to_contain_text("SGD 1,870.00")
    # Before its first statement, what the person typed is what there was.
    page.goto("/?report=balance-sheet&end=2025-12-31")
    expect(held.get_by_role("listitem").filter(has_text="Everyday")).to_contain_text("SGD 400.00")

    # Money on an account of which nobody said what kind it is, is open: counted, listed, and said on Accounts.
    nav = page.get_by_role("navigation", name="Main")
    nav.get_by_role("link", name="Accounts").click()
    form.get_by_label("Name").fill("Flat deposit")
    form.get_by_role("button", name="Add account").click()
    assets.get_by_role("button", name="Opening balance of Flat deposit").click()
    before = page.get_by_role("form", name="Opening balance of Flat deposit")
    before.get_by_label("Date").fill("2026-01-02")
    before.get_by_label("Amount in SGD").fill("800")
    before.get_by_role("button", name="Record").click()
    expect(before).to_have_count(0)
    nav.get_by_role("link", name="To confirm").click()
    point = page.get_by_role("list", name="To confirm").locator(":scope > li").filter(has_text="Flat deposit")
    expect(point).to_contain_text("Say what kind of account it is.")
    point.get_by_role("link", name="Flat deposit").click()
    assets.get_by_role("button", name="Edit Flat deposit").click()
    edit = page.get_by_role("form", name="Edit Flat deposit")
    edit.get_by_label("What is this account?").select_option("bank")
    edit.get_by_role("button", name="Save").click()
    nav.get_by_role("link", name="To confirm").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("To confirm")
    expect(point).to_have_count(0)
