"""A person adds what they own in one way, and says which money paid for it or that they had it already. Every name and
figure is invented; the expected totals are their arithmetic."""

from decimal import Decimal

import pytest
from household_books import report
from test_acceptance import spending
from test_to_confirm import a_model_of_these_files, export, upload_all

EVERYDAY = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "50000.00", "9940.00",
    "2026-01-09,QR 7F3K,-60.00",
    "2026-01-15,MOTOR DEALER,-40000.00",
)  # fmt: skip


def sheet_of(app) -> dict:
    sheet = report(app, "balance-sheet", as_of_date="2026-01-31")
    assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet
    return sheet


def assets(app) -> dict[str, Decimal]:
    return {of["name"]: Decimal(of["amount"]) for of in sheet_of(app)["assets"]}


def earned(app) -> list:
    return report(app, "income-statement", start_date="2026-01-01", end_date="2026-01-31")["income"]


def add(app, **body) -> dict:
    added = app.post("/assets", json={"currency": "SGD", "quantity": "1", "day": "2026-01-15"} | body)
    assert added.status_code == 201, added.text
    return added.json()


@pytest.mark.uc("UC-36")
def test_a_car_paid_from_a_bank_and_a_flat_had_before_are_neither_spending_nor_income(
    start, sign_in, work, model, read_files
):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": EVERYDAY})
    (bank,) = [of for of in app.get("/accounts").json()["items"] if of["nature"] == "bank"]
    assert spending(app) == {"Expense - To Confirm": 40060} and earned(app) == []

    assert add(app, kind="car", name="Old sedan", price="40000", paid_from=bank["id"])["waits"] is False

    assert spending(app) == {"Expense - To Confirm": 60} and earned(app) == []
    assert assets(app) == {bank["name"]: 9940, "Old sedan": 40000}

    add(app, kind="property", name="Harbour flat", price="500000", day="2020-03-01")

    assert spending(app) == {"Expense - To Confirm": 60} and earned(app) == []
    assert assets(app) == {bank["name"]: 9940, "Old sedan": 40000, "Harbour flat": 500000}
    natures = {of["name"]: of["nature"] for of in app.get("/accounts").json()["items"]}
    assert (natures["Old sedan"], natures["Harbour flat"]) == ("other_asset", "property")
    # Neither a car nor a home can be had at any time: a figure without what cannot be had leaves both out.
    rows = app.get("/reports/allocation").json()["rows"]
    had = {of["name"]: row["liquidity"] for row in rows for of in row["lines"]}
    assert (had["Old sedan"], had["Harbour flat"], had[bank["name"]]) == ("illiquid", "illiquid", "liquid")
    left = app.get("/reports/allocation", params={"include_restricted": "false"}).json()
    assert {of["name"] for row in left["rows"] for of in row["lines"]} == {bank["name"]}

    # More of the same thing goes onto its account.
    add(app, kind="gold", name="Gold bar", quantity="2", price="90")
    add(app, kind="gold", name="gold BAR", quantity="1", price="100")

    assert assets(app)["Gold bar"] == 280

    # Paid from an account whose statement lists that day and no such payment: it waits, and is counted nowhere.
    assert add(app, kind="car", name="Second sedan", price="123", paid_from=bank["id"])["waits"] is True
    assert "Second sedan" not in assets(app)


@pytest.mark.uc("UC-35", "UC-36")
def test_a_stock_is_a_trade_paid_or_had_already(start, sign_in, work, model, read_files, rates):
    a_model_of_these_files(model)
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload_all(app, read_files, {"january.csv": EVERYDAY})
    (bank,) = [of for of in app.get("/accounts").json()["items"] if of["nature"] == "bank"]

    add(app, kind="stock", name="qzx", quantity="10", price="100", day="2026-01-20")
    add(app, kind="fund", name="zzf", quantity="4", price="10000", paid_from=bank["id"])

    trades = app.get("/trades").json()["items"]
    found = sorted((of["symbol"], of["cash_account_id"], of["to_reconcile"]) for of in trades)
    assert found == [("QZX", None, False), ("ZZF", bank["id"], False)]
    assert spending(app) == {"Expense - To Confirm": 60} and earned(app) == []
    sheet = sheet_of(app)
    assert Decimal(sheet["total_assets"]) == 9940 + 40000 + 1000
    assert Decimal(sheet["net_income"]) == -60


def test_an_asset_is_refused_without_its_price_or_with_money_that_cannot_pay(start, sign_in):
    app = sign_in(start())
    flat = {"kind": "property", "name": "Harbour flat", "currency": "SGD", "quantity": "1", "day": "2026-01-15"}
    dollars = app.post("/accounts", json={"name": "Dollars", "type": "asset", "currency": "USD"}).json()["id"]

    for body in (flat, flat | {"price": "5", "paid_from": dollars}):
        assert app.post("/assets", json=body).status_code == 422

    assert [of["name"] for of in app.get("/accounts").json()["items"]] == ["Dollars"]


def beside(app) -> dict:
    """The income statement of the first quarter: profit, what changed in value in it, and what did beside it."""
    found = report(app, "income-statement", start_date="2026-01-01", end_date="2026-03-31")
    kept = ("net_profit", "fair_value_change", "other_comprehensive_income", "exchange_gain")
    return {name: Decimal(found[name]) for name in kept}


def held(app, day: str = "2026-03-31") -> dict[str, Decimal]:
    sheet = report(app, "balance-sheet", as_of_date=day)
    assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet
    return {of["name"]: Decimal(of["amount"]) for of in sheet["assets"]}


def value(app, kind: str, name: str, day: str, amount: str) -> None:
    said = {"kind": kind, "name": name, "day": day, "currency": "SGD", "value": amount}
    assert app.put("/valuations", json=said).status_code == 204


@pytest.mark.uc("UC-36")
def test_a_home_that_was_added_and_then_valued_counts_once_and_its_change_is_beside_the_profit(start, sign_in):
    app = sign_in(start())
    add(app, kind="property", name="Harbour flat", price="500000", day="2026-01-15")
    add(app, kind="car", name="Old sedan", price="40000", day="2026-01-15")

    value(app, "property_value", "harbour FLAT", "2026-03-15", "520000")
    value(app, "other_asset", "Old sedan", "2026-03-15", "38000")

    # Each thing once, at what was typed, from the day of the value on.
    assert held(app) == {"Harbour flat": 520000, "Old sedan": 38000}
    assert held(app, "2026-02-28") == {"Harbour flat": 500000, "Old sedan": 40000}
    assert beside(app) == {
        "net_profit": 0,
        "fair_value_change": 0,
        "other_comprehensive_income": 18000,
        "exchange_gain": 0,
    }

    # Let out, the same change is profit; the car's stays beside it.
    assert app.put("/assets/use", json={"name": "Harbour flat", "let": True}).status_code == 204
    assert beside(app) == {
        "net_profit": 20000,
        "fair_value_change": 20000,
        "other_comprehensive_income": -2000,
        "exchange_gain": 0,
    }
    (flat,) = [of for of in app.get("/assets").json()["items"] if of["name"] == "Harbour flat"]
    assert (flat["group"], flat["let"], Decimal(flat["amount"])) == ("property", True, 520000)


@pytest.mark.uc("UC-36")
def test_money_lent_and_a_deposit_are_an_amount_alone_and_a_rate_moves_them_as_exchange(start, sign_in):
    app = sign_in(start())
    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2026-01-09", "rate": "1.3"}).status_code == 204
    add(app, kind="money_lent", name="Lent to Lee", currency="USD", quantity="1000", day="2026-01-10")
    add(app, kind="wealth_product", name="Term deposit", quantity="5000", day="2026-01-10")

    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2026-03-30", "rate": "1.4"}).status_code == 204

    assert held(app) == {"Lent to Lee": 1400, "Term deposit": 5000}
    assert beside(app) == {
        "net_profit": 100,
        "fair_value_change": 0,
        "other_comprehensive_income": 0,
        "exchange_gain": 100,
    }


@pytest.mark.uc("UC-36")
def test_an_asset_page_has_nothing_before_it_was_held_and_steps_from_then_on(start, sign_in):
    app = sign_in(start())
    added = add(app, kind="property", name="Harbour flat", price="500000", day="2026-01-15")
    value(app, "property_value", "Harbour flat", "2026-03-15", "520000")

    found = app.get("/assets/item", params={"kind": "property", "name": "Harbour flat"}).json()

    assert found["account_id"] == added["account_id"]
    steps = [(of["day"], Decimal(of["native_amount"])) for of in found["series"]]
    assert steps[:-1] == [("2026-01-14", 0), ("2026-01-15", 500000), ("2026-03-15", 520000)]
    assert steps[-1][1] == 520000  # to today
    records = [(of["side"], of["origin"], of["day"], Decimal(of["native_amount"])) for of in found["records"]]
    assert records == [(None, "typed", "2026-03-15", 520000), ("BUY", "opening", "2026-01-15", 500000)]
    # The line of a change in value names the thing by its kind and name: the same page.
    named = app.get("/assets/item", params={"kind": "property_value", "name": "HARBOUR flat"}).json()
    assert named["account_id"] == added["account_id"]
    assert app.get("/assets/item", params={"kind": "car", "name": "Harbour boat"}).status_code == 404


@pytest.mark.uc("UC-36")
def test_an_account_that_a_person_opened_is_on_the_balance_sheet_before_money_is_on_it(start, sign_in):
    app = sign_in(start())
    opened = app.post("/accounts", json={"name": "Cash", "type": "asset", "currency": "SGD", "kind": "bank"})
    assert opened.status_code == 201, opened.text

    assert held(app) == {"Cash": 0}


@pytest.mark.uc("UC-17")
def test_a_fund_that_was_had_steps_by_its_units_and_prices(start, sign_in):
    app = sign_in(start())
    added = add(app, kind="fund", name="ZZF", quantity="10", price="100", day="2026-01-15")
    assert added["trade_id"]
    close = {"symbol": "ZZF", "day": "2026-02-10", "currency": "SGD", "price": "110"}
    assert app.put("/prices", json=close).status_code == 204

    found = app.get("/assets/item", params={"symbol": "zzf"}).json()

    steps = [(of["day"], Decimal(of["native_amount"]), Decimal(of["units"])) for of in found["series"]]
    assert steps[:-1] == [("2026-01-14", 0, 0), ("2026-01-15", 1000, 10), ("2026-02-11", 1100, 10)]
    assert steps[-1][1:] == (1100, 10)  # to today
    (trade,) = app.get("/trades").json()["items"]
    assert (trade["had"], trade["to_reconcile"]) == (True, False)
    listed = app.get("/assets").json()
    assert [(of["group"], of["kind"], of["symbol"]) for of in listed["items"]] == [("funds", "fund", "ZZF")]
    assert Decimal(listed["total"]) == 1100
    assert [(of["source"], Decimal(of["price"])) for of in found["prices"]] == [("typed", 110), ("trade", 100)]
    assert [(of["origin"], of["side"]) for of in found["records"]] == [("opening", "BUY")]

    # A trade that was typed wrong is changed where it is: it stays what was had already, so no money moves.
    said = {"day": "2026-01-15", "side": "BUY", "symbol": "ZZF", "units": "20", "currency": "SGD", "price": "100"}
    assert app.put(f"/trades/{added['trade_id']}", json=said).status_code == 204
    (changed,) = app.get("/trades").json()["items"]
    assert (changed["id"], Decimal(changed["units"]), changed["had"]) == (added["trade_id"], 20, True)
    assert held(app) == {"Typed trades holdings": 2200}
    (row,) = app.get("/assets").json()["items"]
    assert (row["kind"], Decimal(row["units"]), Decimal(row["amount"])) == ("fund", 20, 2200)


@pytest.mark.uc("UC-36")
def test_the_payment_of_a_thing_is_said_before_it_is_added(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": EVERYDAY})
    (bank,) = [of for of in app.get("/accounts").json()["items"] if of["nature"] == "bank"]
    car = {"kind": "car", "name": "Old sedan", "currency": "SGD", "quantity": "1", "price": "40000"}
    car |= {"day": "2026-01-15"}
    before = app.get("/accounts").json()["items"]

    def preview(**changed):
        found = app.post("/assets/preview", json=car | changed)
        assert found.status_code == 200, found.text
        return found.json()

    assert preview() == {"outcome": "no_payment", "line": None}
    paid = preview(paid_from=bank["id"])
    assert (paid["outcome"], paid["line"]["day"], Decimal(paid["line"]["amount"])) == ("match", "2026-01-15", 40000)
    assert preview(paid_from=bank["id"], price="123")["outcome"] == "not_listed"
    assert preview(paid_from=bank["id"], day="2026-03-05")["outcome"] == "waits"
    assert app.get("/accounts").json()["items"] == before  # nothing was written

    add(app, **car, paid_from=bank["id"])
    again = preview(paid_from=bank["id"], name="Another sedan")
    assert (again["outcome"], again["line"]["day"]) == ("taken", "2026-01-15")


def test_a_rate_that_a_person_set_is_taken_back_and_the_fetched_one_counts_again(start, sign_in, rates):
    rates.closes["USDSGD"] = "1.35"
    app = sign_in(start(**rates.settings))
    add(app, kind="money_lent", name="Lent to Lee", currency="USD", quantity="1000", day="2026-01-10")

    def closes() -> dict[str, tuple[Decimal, bool]]:
        (usd,) = app.get("/exchange-rates").json()["items"]
        return {of["day"]: (Decimal(of["rate"]), of["stated"]) for of in usd["closes"]}

    day, (fetched, _) = max(closes().items())
    assert app.put("/exchange-rates", json={"currency": "USD", "day": day, "rate": "9"}).status_code == 204
    assert closes()[day] == (9, True)

    gone = {"currency": "USD", "day": day}
    assert app.delete("/exchange-rates", params=gone).status_code == 204
    assert closes()[day] == (fetched, False)
    assert app.delete("/exchange-rates", params=gone).status_code == 404
