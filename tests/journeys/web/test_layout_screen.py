"""The app laid out as its prototype, on a phone and on a wide screen, in both languages. Every name, number and amount
is invented."""

import re
from datetime import datetime

import pytest
from playwright.sync_api import expect
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    PHONE,
    assert_no_sideways_scroll,
    bell,
    booked,
    drop,
    go,
    page,
    preference,
    sign_up,
    web,
)
from test_to_confirm import FILES, a_model_of_these_files

QUARTER = "start=2026-01-01&end=2026-03-31"
WIDE = {"width": 1440, "height": 900}
FILED = {"PAY ACME": "SALARY", "QR 7F3K": "DINING", "XK 4471": "UTILITIES", "ZB TRADING": "SHOPPING"}
TREND = re.compile(r"^Net worth at the end of each month: Jan 2026 SGD\s[\d,]+\.\d\d, Mar 2026 SGD\s[\d,]+\.\d\d$")
GROUPS = {
    "Data": ("Files", "Rows", "Other assets", "Exchange rates", "Accounts", "Journal", "Portfolio", "Reports"),
    "Settings": ("Classification", "Preferences", "Export"),
}
# Every page of the app: the bell is on each.
PAGES = (
    "/ /transactions /chat /more /todo /balance-sheet /income-statement /cash-flow /coverage /files /rows /assets "
    "/accounts /journal /portfolio /reports /classification /settings /export"
).split()


def box(what):
    expect(what).to_be_visible()
    return what.bounding_box()


def left_of(one, other) -> None:
    first, second = box(one), box(other)
    assert first["x"] + first["width"] <= second["x"], (first, second)


def region(screen, name: str):
    return screen.get_by_role("region", name=name, exact=True)


@pytest.mark.uc("UC-40")
def test_the_pages_are_laid_out_for_a_phone_and_for_a_wide_screen(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    model.judges = lambda payers: [
        {"index": of["index"], "category": FILED[of["text"]], "why": "printed"} for of in payers
    ]
    rates.closes["USDSGD"] = "2"
    work(**model.settings, **rates.settings)
    page.clock.set_fixed_time(datetime(2026, 4, 15))  # which statements are missing hangs on today
    sign_up(page)
    drop(page, FILES)  # January and March of one account, so February is in no file, and January of another
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(len(FILES), timeout=120_000)
    nav = page.get_by_role("navigation", name="Main")

    # A phone: Home is one column, in this order, without what only a wide screen has room for.
    page.set_viewport_size(PHONE)
    page.goto(f"/?{QUARTER}")
    cards = ("Balance sheet", "Income statement", "Cash flow", "Statement coverage")
    tops = [box(region(page, name))["y"] for name in cards]
    assert tops == sorted(tops), tops
    expect(region(page, "Spending by category")).to_be_hidden()
    expect(region(page, "Latest transactions")).to_be_hidden()
    # Net worth has its way beside it: a month without a statement is dashed, before and after it.
    trend = region(page, "Balance sheet").get_by_role("img", name=TREND)
    expect(trend).to_be_visible()
    expect(trend.locator("line")).to_have_count(2)
    expect(trend.locator("line[stroke-dasharray]")).to_have_count(2)
    # The income statement says what a change of value adds, and the profit with it.
    for words in ("Income", "Expenses", "Fair value change", "Net profit"):
        expect(region(page, "Income statement").get_by_text(words, exact=True)).to_be_visible()
    assert_no_sideways_scroll(page)
    waiting = bell(page)
    expect(waiting).to_have_text(re.compile(r"^[1-9]\d*$"))
    count = waiting.inner_text()
    assert box(waiting)["y"] < box(region(page, "Balance sheet"))["y"]

    # The bell, with the same count, on every page.
    for address in PAGES:
        page.goto(address)
        expect(waiting, address).to_have_text(count)
        assert_no_sideways_scroll(page)

    # The bar has four tabs, and More is two groups.
    expect(nav.get_by_role("link")).to_have_text(["Home", "Audit", "Chat", "More"])
    nav.get_by_role("link", name="More", exact=True).click()
    expect(page).to_have_url("/more")
    menu = page.get_by_role("navigation", name="More")
    expect(menu.get_by_role("heading")).to_have_text(list(GROUPS))
    for group, names in GROUPS.items():
        links = menu.get_by_role("region", name=group, exact=True).get_by_role("link")
        expect(links).to_have_text([re.compile(f"^{name}") for name in names])
    go(page, "Journal")
    expect(menu).to_be_hidden()  # a phone has the page alone

    # What is behind a line, and what adds things, cover the screen from its side.
    page.goto(f"/income-statement?{QUARTER}")
    region(page, "Total spending").get_by_role("button", name=re.compile("^Dining")).click()
    behind = page.get_by_role("dialog", name="Behind Dining")
    expect(behind).to_have_attribute("aria-modal", "true")
    at = box(behind)  # a sheet at the foot of a phone, as wide as it
    assert (at["x"], at["width"], at["y"] + at["height"]) == (0, PHONE["width"], PHONE["height"])
    behind.get_by_role("button", name="Close").click()

    # What no file says leads on too: to where the missing statement is added.
    region(page, "Total spending").get_by_role("button", name=re.compile("Add statements")).click()
    expect(page).to_have_url("/files")

    # A wide screen: Home is three columns.
    page.set_viewport_size(WIDE)
    page.goto(f"/?{QUARTER}")
    sheet, income, latest = (
        region(page, name) for name in ("Balance sheet", "Income statement", "Latest transactions")
    )
    spending = region(page, "Spending by category")
    left_of(sheet, income)
    left_of(income, latest)
    assert box(spending)["x"] == box(income)["x"] and box(spending)["y"] > box(region(page, "Cash flow"))["y"]
    assert box(region(page, "Statement coverage"))["x"] == box(sheet)["x"]
    # The largest first. February is in no file: what left the account meanwhile is spent, and unexplained.
    expect(spending.get_by_role("listitem")).to_have_text(
        [
            re.compile(r"^Unexplained\s*SGD\s370\.00$"),
            re.compile(r"^Shopping\s*SGD\s120\.00$"),  # 60 dollars at 2
            re.compile(r"^Utilities\s*SGD\s115\.00$"),
            re.compile(r"^Dining\s*SGD\s40\.00$"),
        ]
    )
    movements = latest.get_by_role("link")
    expect(movements).to_have_count(6)
    expect(movements.first).to_contain_text("XK 4471-SGD 25.00")
    expect(movements.first).to_contain_text("Mar 12, 2026")
    movements.first.click()
    expect(page).to_have_url(re.compile(r"/transactions/[0-9a-f-]+$"))

    # A card of Home leads to its page. The coverage is one of them.
    page.goto(f"/?{QUARTER}")
    region(page, "Statement coverage").get_by_role("link", name=re.compile("^Fill the gaps")).click()
    expect(page).to_have_url("/coverage")

    # The level under a line stands beside the statement, which stays in use.
    page.goto(f"/income-statement?{QUARTER}")
    spent = region(page, "Total spending")
    dining = spent.get_by_role("button", name=re.compile("^Dining"))
    dining.click()
    behind = page.get_by_role("dialog", name="Behind Dining")
    expect(behind).to_contain_text("QR 7F3K")
    assert behind.get_attribute("aria-modal") is None
    expect(dining).to_have_attribute("aria-current", "true")
    left_of(spent, behind)
    spent.get_by_role("button", name=re.compile("^Shopping")).click()
    expect(page.get_by_role("dialog", name="Behind Shopping")).to_contain_text("ZB TRADING")
    expect(page.get_by_role("dialog")).to_have_count(1)
    expect(dining).not_to_have_attribute("aria-current", "true")
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    # It closes with the period that it was of.
    dining.click()
    expect(behind).to_be_visible()
    page.get_by_role("button", name="Previous period").click()
    expect(page.get_by_role("dialog")).to_have_count(0)

    # A sheet stands in the middle of the screen.
    nav.get_by_role("button", name="Add").click()
    adding = box(page.get_by_role("dialog"))
    assert abs(adding["x"] + adding["width"] / 2 - WIDE["width"] / 2) <= 1, adding
    assert abs(adding["y"] + adding["height"] / 2 - WIDE["height"] / 2) <= 1, adding
    assert adding["height"] < WIDE["height"], adding
    page.keyboard.press("Escape")

    # More opens its first page with the menu beside it, and each page of the menu keeps it there.
    nav.get_by_role("link", name="More", exact=True).click()
    expect(page).to_have_url("/files")
    left_of(menu, page.get_by_role("heading", level=1, name="Files"))
    go(page, "Journal")
    left_of(menu, page.get_by_role("heading", level=1, name="Journal"))
    expect(menu.get_by_role("link", name="Journal")).to_have_attribute("aria-current", "page")
    expect(nav.get_by_role("link", name="More", exact=True)).to_have_attribute("aria-current", "page")
    expect(bell(page)).to_have_text(count)
    assert_no_sideways_scroll(page)

    # The same in Chinese.
    page.goto("/settings")
    preference(page, "Language")
    page.get_by_role("button", name="中文").click()
    expect(page.locator("html")).to_have_attribute("lang", "zh-CN")
    expect(menu).to_be_hidden()  # its name is another now
    expect(page.get_by_role("navigation", name="更多").get_by_role("heading")).to_have_text(["数据", "设置"])
    page.goto(f"/?{QUARTER}")
    for name in ("资产负债表", "利润表", "现金流量表", "账单记录", "支出分类", "最近几笔"):
        expect(region(page, name)).to_be_visible()
    expect(region(page, "资产负债表").get_by_role("img", name=re.compile("^每月底的净资产："))).to_be_visible()
    expect(region(page, "利润表").get_by_text("净利润", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name=f"要你处理 {count} 件")).to_be_visible()
    page.set_viewport_size(PHONE)
    assert_no_sideways_scroll(page)
    expect(page.get_by_role("link", name=f"要你处理 {count} 件")).to_be_visible()
