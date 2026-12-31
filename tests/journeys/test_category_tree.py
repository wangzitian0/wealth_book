"""The categories as a tree under the fixed levels of an accounting standard, and the statements as that tree: what a
person adds to it, what counts into each node, and what the income statement says down to net profit. Every figure is
the arithmetic of the invented files and values."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_packages import state_rate
from test_to_confirm import DOLLARS, JANUARY, a_model_of_these_files, open_points, say, upload_all
from test_valuations import typed

QUARTER = {"start_date": "2026-01-01", "end_date": "2026-03-31"}
JANUARY_DAYS = {"start_date": "2026-01-01", "end_date": "2026-01-31"}


def books_of_january(start, sign_in, work, model, read_files, **files: bytes):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY} | files)
    booked(app)
    return app


def tree(app) -> dict[str, dict]:
    """The category tree of the chosen standard, by the reference of each node."""
    found = app.get("/categories")
    assert found.status_code == 200, found.text
    return {of["ref"]: of for of in found.json()["nodes"]}


def under(app, standard_parent: str) -> list[str]:
    """The labels of the nodes directly under one, in the order that the standard gives them."""
    return [of["label"] for of in tree(app).values() if of["parent"] == standard_parent]


def add(app, parent: str, name: str) -> dict:
    made = app.post("/category-nodes", json={"parent": parent, "name": name})
    assert made.status_code == 201, made.text
    return made.json()


def put_on(app, row_id: str, node: dict) -> None:
    say(app, row_id, node["category"], account=node["account"])


def way_up(statement: dict, key: str | None) -> list[str]:
    """A node and every node above it."""
    parents = {of["key"]: of["parent"] for of in statement["nodes"]}
    found = []
    while key is not None:
        found.append(key)
        key = parents[key]
    return found


def total_of(statement: dict, key: str) -> Decimal:
    """What counts into a node: every line on it and below it."""
    lines = [*statement["income"], *statement["expenses"]]
    return sum((Decimal(of["amount"]) for of in lines if key in way_up(statement, of["node"])), Decimal(0))


@pytest.mark.uc("UC-31")
def test_a_posting_on_a_node_of_ones_own_counts_into_every_node_above_it(start, sign_in, work, model, read_files):
    app = books_of_january(start, sign_in, work, model, read_files)
    rows = {of["name"]: of["row_id"] for of in open_points(app)}

    # The upper levels are those of the standard, and locked. The categories that the books use stand under them.
    nodes = tree(app)
    assert nodes["GROCERIES"]["parent"] == "expense.operating" and nodes["expense.operating"]["parent"] == "expense"
    assert under(app, "expense") == ["operating_expenses", "finance_costs", "income_tax_expense"]

    vegetables = add(app, "GROCERIES", "Vegetables")
    assert (vegetables["category"], vegetables["account"]) == ("GROCERIES", "Vegetables")
    leafy = add(app, vegetables["ref"], "Leafy")
    tools = add(app, "expense.operating", "Tools")
    put_on(app, rows["QR 7F3K"], leafy)
    put_on(app, rows["XK 4471"], tools)

    statement = report(app, "income-statement", **JANUARY_DAYS)
    line = {of["name"]: of for of in [*statement["income"], *statement["expenses"]]}
    up = [leafy["ref"], vegetables["ref"], "GROCERIES", "expense.operating", "expense"]
    assert way_up(statement, line["Leafy"]["node"]) == up
    assert way_up(statement, line["Tools"]["node"]) == [tools["ref"], "expense.operating", "expense"]
    assert way_up(statement, line["Income - Salary"]["node"]) == ["SALARY", "income.revenue", "income"]
    for key, amount in ((leafy["ref"], 40), ("GROCERIES", 40), (tools["ref"], 90), ("expense.operating", 130)):
        assert total_of(statement, key) == amount, key
    assert total_of(statement, "expense") == Decimal(statement["total_expenses"]) == 130

    # A posting can stand on an upper node itself.
    finance = tree(app)["expense.finance"]
    put_on(app, rows["XK 4471"], finance)
    statement = report(app, "income-statement", **JANUARY_DAYS)
    assert [of["node"] for of in statement["expenses"] if Decimal(of["amount"]) == 90] == ["expense.finance"]

    # Another standard names and orders the upper levels its own way. The person's nodes stay where they are.
    assert app.patch("/settings", json={"accounting_standard": "US"}).status_code == 200
    assert under(app, "expense") == ["operating_expenses", "interest_expense", "income_taxes"]
    assert tree(app)[leafy["ref"]]["parent"] == vegetables["ref"]

    # A name that is taken there is refused, and so is a node under one that there is not.
    assert app.post("/category-nodes", json={"parent": "GROCERIES", "name": "vegetables"}).status_code == 422
    assert app.post("/category-nodes", json={"parent": "TRANSFER", "name": "Spare"}).status_code == 404

    # A node that is taken away takes what is below it. What was posted there stays in its category.
    assert app.delete(f"/category-nodes/{vegetables['ref']}").status_code == 204
    assert {vegetables["ref"], leafy["ref"]}.isdisjoint(tree(app))
    statement = report(app, "income-statement", **JANUARY_DAYS)
    assert [of["node"] for of in statement["expenses"] if Decimal(of["amount"]) == 40] == ["GROCERIES"]
    # Its name goes with it: no line and no choice is left under it.
    assert not {of["name"] for of in statement["expenses"]} & {"Leafy", "Vegetables"}
    offered = [name for of in app.get("/categories").json()["items"] for name in of["accounts"]]
    assert not {"Leafy", "Vegetables"} & set(offered), offered


@pytest.mark.uc("UC-31")
def test_the_income_statement_goes_down_to_net_profit(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    state_rate(app, "1.25")
    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2026-01-30", "rate": "1.5"}).status_code == 204
    upload_all(app, read_files, {"january.csv": JANUARY, "dollars.csv": DOLLARS})
    booked(app)
    before, after = "2025-12-31", "2026-01-31"
    for kind, name, was, now in (
        ("property_value", "Harbour flat", "1000", "1200"),  # the own home: other comprehensive income
        ("other_asset", "Old car", "100", "80"),
        ("let_property_value", "Quay unit", "500", "600"),  # a let property and stock: profit
        ("rsu", "Orchard grant", "400", "450"),
    ):
        typed(app, kind=kind, name=name, day=before, currency="SGD", value=was)
        typed(app, kind=kind, name=name, day=after, currency="SGD", value=now)
    # A debt in dollars that stayed as it was: what the rate did to it is the exchange gain's, as of money.
    for day in (before, after):
        typed(app, kind="other_liability", name="Desk loan", day=day, currency="USD", value="100")
    # Owned before, recorded now: no gain of any kind.
    typed(app, kind="other_asset", name="Sail boat", day="2026-01-15", currency="SGD", value="300")

    found = report(app, "income-statement", **JANUARY_DAYS)
    figures = ("net_income", "fair_value_change", "exchange_gain", "net_profit", "other_comprehensive_income")
    # 1000 of salary less 130, and 60 dollars at the close before their day, 1.25; the 440 dollars held gained 110 by
    # the rate, and the 100 that are owed cost 25 more.
    assert [Decimal(found[name]) for name in figures] == [
        795,
        150,
        85,
        1030,
        180,
    ]
    lines = {
        side: {of["name"]: Decimal(of["amount"]) for of in found[side]}
        for side in ("fair_value_lines", "comprehensive_lines")
    }
    assert lines == {
        "fair_value_lines": {"Quay unit": 100, "Orchard grant": 50},
        "comprehensive_lines": {"Harbour flat": 200, "Old car": -20},
    }
    # Net worth changed by the net profit, the other comprehensive income and what was recorded now.
    overview = app.get("/reports/overview", params=JANUARY_DAYS | {"start_date": "2026-01-01"}).json()
    worth = [Decimal(report(app, "balance-sheet", as_of_date=day)["net_assets"]) for day in (before, after)]
    added = Decimal("1000") + Decimal("625") + Decimal("300")  # what the accounts opened with, and the boat
    assert worth[1] - worth[0] == 1030 + 180 + added
    assert Decimal(overview["income_statement"]["net_profit"]) == 1030

    # A statement of one side is of that side alone.
    spent = report(app, "income-statement", **JANUARY_DAYS, account_type="expense")
    assert [Decimal(spent[name]) for name in ("fair_value_change", "exchange_gain")] == [0, 0]


@pytest.mark.uc("UC-31")
def test_a_total_over_several_months_is_marked_with_its_range(start, sign_in, work, model, read_files):
    app = books_of_january(start, sign_in, work, model, read_files)
    everyday = next(of["id"] for of in app.get("/accounts").json()["items"] if of["name"] == "2333")
    total = {"account_id": everyday, "first_month": "2026-02", "last_month": "2026-03", "change": "-100"}
    assert app.post("/noted-totals", json=total).status_code == 201
    booked(app)

    months = {of["period_start"]: of for of in report(app, "income-statement", **QUARTER)["trends"]}
    assert Decimal(months["2026-03-01"]["unexplained"]) == -100
    assert months["2026-03-01"]["unexplained_months"] == ["2026-02", "2026-03"]
    assert months["2026-01-01"]["unexplained_months"] == []


@pytest.mark.uc("UC-42")
def test_the_balance_sheet_stands_under_the_levels_of_the_standard(start, sign_in, work, model, read_files):
    app = books_of_january(start, sign_in, work, model, read_files)
    held = {
        "Shares at a broker": "investment",
        "Unit trust": "fund",
        "Quay unit": "investment_property",
        "Pension pot": "retirement_and_insurance",
        "Flat deposit": None,  # nobody said what it is: money
    }
    balances = {}
    for name, kind in held.items():
        made = app.post("/accounts", json={"name": name, "type": "asset", "currency": "SGD", "kind": kind})
        assert made.status_code == 201, made.text
        balances[made.json()["id"]] = "100"
    opened = app.put("/accounts/opening-balances", json={"day": "2026-01-01", "balances": balances})
    assert opened.status_code == 204, opened.text
    for kind, name, value in (
        ("property_value", "Harbour flat", "1200"),
        ("let_property_value", "Canal shop", "900"),
        ("esop", "Kite grant", "50"),
        ("mortgage_balance", "Harbour flat loan", "700"),
        ("tax_payable", "Income tax", "30"),
    ):
        typed(app, kind=kind, name=name, day="2026-01-31", currency="SGD", value=value)

    def stands() -> tuple[dict, list[str]]:
        """Each line of the sheet with the node of the category tree that it stands on, and the nodes of the sheet. The
        classification page shows the tree of `/categories`: each node of the sheet is there, under its side and by
        the same name."""
        sheet = report(app, "balance-sheet", as_of_date="2026-01-31")
        nodes = tree(app)
        for of in sheet["nodes"]:
            there = nodes[of["key"]]
            assert (there["label"], there["parent"]) == (of["label"], of["key"].split(".")[0])
            assert (there["category"], there["account"]) == (None, None)  # no posting is booked on it
        order = [of["key"] for of in sheet["nodes"]]
        assert order == [ref for ref in nodes if ref in order]
        return {of["name"]: of["node"] for of in [*sheet["assets"], *sheet["liabilities"]]}, order

    lines, order = stands()
    assert lines == {
        "2333": "assets.cash",
        "Flat deposit": "assets.cash",
        "Shares at a broker": "assets.fair_value",
        "Kite grant (esop)": "assets.fair_value",
        "Unit trust": "assets.funds",
        "Quay unit": "assets.investment_property",
        "Canal shop (let property)": "assets.investment_property",
        "Harbour flat (property)": "assets.private",
        "Pension pot": "assets.private",
        "Harbour flat loan (mortgage balance)": "liabilities.financial",
        "Income tax (tax payable)": "liabilities.financial",
    }
    assert order == [
        "assets.cash",
        "assets.fair_value",
        "assets.funds",
        "assets.investment_property",
        "assets.private",
        "liabilities.financial",
    ]
    assert tree(app)["assets.fair_value"]["label"] == "financial_assets_at_fair_value"
    assert [of["ref"] for of in tree(app).values() if of["kind"] == "side"] == [
        "income",
        "expense",
        "assets",
        "liabilities",
    ]
    # No category of one's own goes under a level of the sheet: what stands there is an account or a thing.
    refused = app.post("/category-nodes", json={"parent": "assets.cash", "name": "Jar"})
    assert refused.status_code == 404, refused.text

    # The other standard names its levels its own way, and has no level of its own for property that is let.
    assert app.patch("/settings", json={"accounting_standard": "US"}).status_code == 200
    lines, order = stands()
    assert lines["Quay unit"] == lines["Canal shop (let property)"] == "assets.private"
    assert order == ["assets.cash", "assets.fair_value", "assets.funds", "assets.private", "liabilities.financial"]
    assert tree(app)["assets.fair_value"]["label"] == "marketable_securities"
