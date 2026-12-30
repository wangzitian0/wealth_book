"""Labels in a browser, on a phone: a person makes one, the model files a payer under it, and the person says another."""

import pytest
from playwright.sync_api import expect
from test_screens import PHONE, assert_no_sideways_scroll, drop, page, sign_up, web  # noqa: F401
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
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)
    page.set_viewport_size(PHONE)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="更多").click()
    page.get_by_role("main").get_by_role("link", name="标签").click()
    group = page.get_by_role("region", name="专项")
    group.get_by_role("button", name="新标签").click()
    group.get_by_label("新标签名").fill("孩子")
    group.get_by_role("button", name="保存").click()
    made = group.locator("div", has_text="孩子").filter(has_text="1 笔").first
    expect(made).to_be_visible(timeout=60_000)
    assert_no_sideways_scroll(page)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="审计").click()
    page.get_by_role("link", name="QR 7F3K").click()
    labels = page.get_by_role("region", name="标签")
    expect(labels.get_by_role("button", name="专项：")).to_contain_text("孩子")
    assert_no_sideways_scroll(page)

    labels.get_by_role("button", name="专项：").click()
    page.get_by_role("dialog").get_by_role("button", name="不打标").click()
    expect(labels.get_by_role("button", name="专项：")).to_contain_text("未打标")
    labels.get_by_role("button", name="专项：").click()
    page.get_by_role("dialog").get_by_role("button", name="按默认").click()
    expect(labels.get_by_role("button", name="专项：")).to_contain_text("孩子")

    labels.get_by_role("button", name="用途：").click()
    page.get_by_role("dialog").get_by_role("button", name="餐饮").click()
    expect(labels.get_by_role("button", name="用途：")).to_contain_text("餐饮")
    assert_no_sideways_scroll(page)
