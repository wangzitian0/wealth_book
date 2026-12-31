"""The open list in a browser: after an upload a person sees what no file says, the most money first, and says
what it was."""

import re
from datetime import datetime

import pytest
from playwright.sync_api import expect
from test_clean_file import EXPORT, a_model_of_the_clean_files
from test_pictures import a_model_of_the_cheques, pdf
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    AREA,
    PHONE,
    assert_above_the_bar,
    drop,
    page,
    sign_up,
    web,
)
from test_to_confirm import FILES, MARCH, a_model_of_these_files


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
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(len(FILES), timeout=120_000)
    # The list of files says which of them do not add up.
    expect(listed.get_by_text("Does not add up", exact=True).first).to_be_visible()
    expect(listed.get_by_text("Adds up", exact=True).first).to_be_visible()
    # Under the files: which months of each account they hold. February of the one is in no file.
    covered = page.get_by_role("region", name="Statement coverage")
    everyday = covered.get_by_role("listitem", name="2333", exact=True)
    expect(everyday.get_by_role("list", name="Months of 2333").get_by_role("listitem")).to_have_text(
        ["Jan 2026", "Feb 2026 missing · Upload", "Mar 2026"]
    )
    # A month that no file holds leads to where files are dropped.
    everyday.get_by_role("link", name="Upload Feb 2026 of 2333").click()
    expect(page).to_have_url(re.compile("/files#upload$"))
    expect(page.get_by_text(AREA)).to_be_in_viewport()
    expect(everyday).to_contain_text("No file covers Feb 1, 2026 – Feb 28, 2026.")
    expect(everyday).to_contain_text("The latest file reaches Mar 31, 2026")
    expect(everyday).to_contain_text("Balance SGD 2,485.00.")
    expect(covered.get_by_role("listitem", name="5666", exact=True)).to_contain_text("Old")

    # What is to do is counted in the navigation on every page and on the bell of Home: the six points, and the
    # statements that are missing.
    nav = page.get_by_role("navigation", name="Main")
    waiting = nav.get_by_role("link", name="要你处理")
    expect(waiting).to_have_text("要你处理7")
    nav.get_by_role("link", name="首页").click()
    page.get_by_role("link", name="待办 7 件").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("要你处理")
    expect(page.get_by_role("region", name="缺账单")).to_contain_text("2333：2026年2月")
    open_points = page.get_by_role("list", name="要你处理", exact=True).locator(":scope > li")
    # The file that could not be read, then by the money: 370, 60 dollars, 115, 40 and 10.
    expect(open_points).to_have_count(6)
    for place, words in enumerate(["broken.pdf", "没有账单覆盖", "USD 60.00", "SGD 115.00", "SGD 40.00", "对不上"]):
        expect(open_points.nth(place)).to_contain_text(words)
    payer = open_points.filter(has_text="XK 4471")
    payer.get_by_text("逐笔看").click()
    expect(payer.get_by_role("list", name="XK 4471 的每一笔").get_by_role("listitem")).to_have_count(2)

    # Several answers are chosen and saved together. A word on a payer files all of its payments.
    for name, category in {"XK 4471": "UTILITIES", "QR 7F3K": "DINING", "ZB TRADING": "SHOPPING"}.items():
        open_points.filter(has_text=name).get_by_label(f"{name} 的分类", exact=True).select_option(category)
    expect(open_points).to_have_count(6)  # nothing is said until it is saved
    # An account that is not there yet is named with the answer.
    rent = open_points.filter(has_text="XK 4471")
    rent.get_by_role("button", name="记到我自己的账户").first.click()
    rent.get_by_label("XK 4471 的账户", exact=True).fill("Storage unit")
    # On a phone, one row of tabs stands at the bottom. It covers neither what saves the answers nor the end of a page,
    # and the pages that it has no room for are under More.
    wide = page.viewport_size
    page.set_viewport_size(PHONE)
    page.evaluate("window.scrollTo(0, 0)")
    assert_above_the_bar(page, page.get_by_role("button", name="保存 3 个回答"))
    assert_above_the_bar(page, page.get_by_role("button", name="放弃"))
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    assert_above_the_bar(page, open_points.last)
    bar = page.get_by_role("navigation", name="Main")
    expect(bar.get_by_role("link")).to_have_text(["首页", "审计", "聊天", "更多7"])
    page.set_viewport_size(wide)
    # What is chosen and not saved is still there after a look at another page, and after a reload.
    waiting.click()
    page.get_by_role("navigation", name="Main").get_by_role("link", name="手工记账").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("手工记账")
    waiting.click()
    expect(rent.get_by_label("XK 4471 的账户", exact=True)).to_have_value("Storage unit")
    page.reload()
    expect(open_points.filter(has_text="QR 7F3K").get_by_label("QR 7F3K 的分类", exact=True)).to_have_value(
        "DINING"
    )
    expect(rent.get_by_label("XK 4471 的账户", exact=True)).to_have_value("Storage unit")
    page.get_by_role("button", name="保存 3 个回答").click()
    expect(open_points).to_have_count(3)
    expect(waiting).to_have_text("要你处理4")
    # Every payer is listed below, with its answer to change or to take back.
    page.get_by_text("所有付款方", exact=False).click()
    payers = page.get_by_role("list", name="所有付款方", exact=True).locator(":scope > li")
    xk = payers.filter(has_text="XK 4471")
    expect(xk).to_contain_text("你定过它是什么。记在你的账户 Storage unit。")
    xk.get_by_text("逐笔看").click()
    xk.get_by_label("3月12日 XK 4471 的分类").select_option("DINING")
    page.get_by_role("button", name="保存 1 个回答").click()
    expect(xk).to_have_count(2)
    xk.filter(has_text="SGD 90.00").get_by_label("XK 4471 的分类", exact=True).select_option("take back")
    page.get_by_role("button", name="保存 1 个回答").click()
    expect(xk.filter(has_text="SGD 90.00")).to_contain_text("没有文件说是干什么的")

    # A statement names no payee for a cheque; the picture in the file does, and the list says so.
    a_model_of_the_cheques(model)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="文件").click()
    drop(page, {"march.pdf": pdf("March")})
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(len(FILES) + 1, timeout=120_000)
    waiting.click()
    page.get_by_text("所有付款方", exact=False).click()
    league = payers.filter(has_text="City League")
    league.get_by_text("逐笔看").click()
    expect(league.get_by_role("list", name="City League 的每一笔")).to_contain_text(
        "CHECK 101 · paid to City League, for fees"
    )

    # A person has the payers judged once more, here by a model that has learnt what it did not know.
    judge = model.judges
    model.judges = lambda listed: [{**said, "category": "OFFICE", "why": "learnt"} for said in judge(listed)]
    page.get_by_role("button", name="重新判断付款方").click()
    expect(page.get_by_text("重新判断了", exact=False)).to_be_visible(timeout=120_000)
    expect(payers.filter(has_text="City League").get_by_label("City League 的分类", exact=True)).to_have_value("OFFICE")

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
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    listed.get_by_role("link", name="march.csv", exact=True).click()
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
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    # Nothing is counted in the navigation, the list is empty, and the reports say that nothing is open.
    waiting = page.get_by_role("navigation", name="Main").get_by_role("link", name="要你处理")
    waiting.click()
    expect(page.get_by_text("没有要你处理的事了。")).to_be_visible()
    expect(waiting).to_have_text("要你处理")
    page.goto("/reports?report=quality&end=2026-04-30")
    expect(page.get_by_test_id("quality-score")).to_have_text("100 of 100")
    page.goto("/reports?report=packages&start=2026-04-01&end=2026-04-30")
    readiness = page.get_by_role("region", name="Readiness")
    expect(readiness).to_contain_text("Ready")
    expect(readiness).to_contain_text("Nothing is open.")
