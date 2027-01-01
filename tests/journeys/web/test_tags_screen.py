"""Classification in a browser, on a phone: a person makes a label, the model files a payer under it, the person accepts
and changes what the payers are, and gives each share of a split its own labels."""

import re

import pytest
from playwright.sync_api import expect
from test_screens import (  # noqa: F401
    PHONE,
    assert_no_sideways_scroll,
    booked,
    drop,
    from_menu,
    page,
    pick,
    sign_up,
    web,
)
from test_tags import answers_labels
from test_to_confirm import JANUARY, a_model_of_these_files


@pytest.mark.uc("UC-53")
def test_a_person_makes_a_label_and_files_a_transaction_on_a_phone(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    model.labels = answers_labels({"QR 7F3K": "孩子"})
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"january.csv": JANUARY})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(1, timeout=120_000)
    page.set_viewport_size(PHONE)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="More").click()
    page.get_by_role("main").get_by_role("link", name="Classification").click()
    group = page.get_by_role("region", name="Projects")
    group.get_by_role("button", name="New label").click()
    group.get_by_label("New label name").fill("孩子")
    group.get_by_role("button", name="Save").click()
    made = group.locator("div", has_text="孩子").filter(has_text="1 transaction").first
    expect(made).to_be_visible(timeout=60_000)
    judged = page.get_by_role("region", name="Judged again by the model")
    expect(judged).to_contain_text("For the new label 孩子, the model moved 1 transaction.")
    assert_no_sideways_scroll(page)

    # What nobody could sort comes first. One tap takes a suggestion, and another category is chosen beside it.
    waiting = page.get_by_role("region", name="To sort")
    expect(waiting.get_by_role("listitem")).to_have_text(
        [re.compile(name) for name in ("XK 4471", "QR 7F3K", "PAY ACME")]
    )
    # Only what has no category waits to be sorted: what the model sorted is booked, and is offered apart.
    expect(waiting.get_by_role("heading", level=2)).to_have_text(re.compile(r"^To sort\s*2 payers$"))
    expect(waiting.get_by_role("heading", level=3)).to_have_text(re.compile(r"^Sorted by the model\s*1 payer$"))
    waiting.get_by_role("button", name="Book PAY ACME as Salary").click()
    expect(waiting.get_by_role("listitem")).to_have_count(2)
    waiting.get_by_role("button", name="Choose a category for QR 7F3K").click()
    page.get_by_role("dialog", name="Category of QR 7F3K").get_by_role("button", name="Dining", exact=True).click()
    expect(waiting.get_by_role("listitem")).to_have_count(1)
    rules = page.get_by_role("region", name="Rules for payers")
    rules.get_by_text("2 rules remembered").click()
    expect(rules.get_by_role("listitem")).to_have_text(
        [re.compile("Paid to QR 7F3K: Dining"), re.compile("Received from PAY ACME: Salary")]
    )
    assert_no_sideways_scroll(page)
    rules.get_by_role("button", name="Undo the rule for QR 7F3K").click()
    expect(waiting.get_by_role("listitem")).to_have_count(2)
    group.get_by_label("Several labels per transaction").click()
    expect(group.get_by_label("Several labels per transaction")).to_be_checked()  # once the server has it
    expect(group).to_contain_text("This group only filters")
    group.get_by_role("button", name="New label").click()
    group.get_by_label("New label name").fill("装修")
    group.get_by_role("button", name="Save").click()
    expect(group.get_by_role("button", name="Delete 装修")).to_be_visible()

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Audit").click()
    page.get_by_role("link", name="QR 7F3K").click()
    labels = page.get_by_role("region", name="Labels")
    expect(labels.get_by_role("button", name="Projects:")).to_contain_text("孩子")
    assert_no_sideways_scroll(page)

    labels.get_by_role("button", name="Projects:").click()
    page.get_by_role("dialog").get_by_role("button", name="No label").click()
    expect(labels.get_by_role("button", name="Projects:")).to_contain_text("No label")
    labels.get_by_role("button", name="Projects:").click()
    page.get_by_role("dialog").get_by_role("button", name="Use default").click()
    expect(labels.get_by_role("button", name="Projects:")).to_contain_text("孩子")

    labels.get_by_role("button", name="Use:").click()
    page.get_by_role("dialog").get_by_role("button", name="Dining").click()
    expect(labels.get_by_role("button", name="Use:")).to_contain_text("Dining")
    assert_no_sideways_scroll(page)

    # A split, and each share with labels of its own: of a group that takes several, one tap for each.
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Audit").click()
    page.get_by_role("link", name="XK 4471").click()
    from_menu(page, "Split")
    form = page.get_by_role("form", name="Split")
    for part, (category, amount) in enumerate((("Dining", "60"), ("Groceries", "30")), 1):
        pick(page, form, f"Category of part {part}", category)
        form.get_by_label(f"Amount of part {part}").fill(amount)
    form.get_by_role("button", name="Save").click()
    groceries = page.get_by_role("region", name="Labels of Groceries")
    groceries.get_by_role("button", name="Projects:").click()
    sheet = page.get_by_role("dialog")
    for name in ("孩子", "装修"):
        sheet.get_by_role("button", name=name).click()
        expect(sheet.get_by_role("button", name=name)).to_have_attribute("aria-pressed", "true")
    sheet.get_by_role("button", name="Close").click()
    expect(groceries.get_by_role("button", name="Projects:")).to_contain_text("孩子, 装修")
    expect(page.get_by_role("region", name="Labels of Dining").get_by_role("button", name="Projects:")).to_contain_text(
        "No label"
    )
    assert_no_sideways_scroll(page)

    # What the model moved for the new label is taken back where it was said. What the person said stays.
    page.goto("/classification")
    judged = page.get_by_role("region", name="Judged again by the model")
    judged.get_by_role("button", name="Undo").first.click()
    expect(judged.get_by_role("button", name="Undo")).to_have_count(0)
