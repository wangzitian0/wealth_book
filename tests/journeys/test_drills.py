"""From a figure of a report to what it is made of: each breakdown adds up exactly to the figure that it explains. The
statements, names and closes are invented; every figure is their arithmetic."""

from decimal import Decimal

import pytest
from household_books import MERIDIAN_LAYOUT, report
from test_file_page import judged_as
from test_holdings import EXPORT as HOLDINGS
from test_to_confirm import FILES, LAYOUT, a_model_of_these_files, export, upload_all

NOBODY = "00000000-0000-0000-0000-000000000001"
PERIOD = {"start_date": "2026-01-01", "end_date": "2026-04-30"}


def close(app, day: str, rate: str) -> None:
    assert app.put("/exchange-rates", json={"currency": "USD", "day": day, "rate": rate}).status_code == 204


def total(of: list[dict], name: str = "amount") -> Decimal:
    return sum((Decimal(each[name]) for each in of if each[name] is not None), Decimal(0))


def sheet_lines(app, day: str) -> list[dict]:
    sheet = report(app, "balance-sheet", as_of_date=day)
    assert sheet["is_balanced"], sheet
    return [*sheet["assets"], *sheet["liabilities"]]


def account_of(app, account_id: str, period: dict) -> dict:
    """The statement of a line, held against the sheet of the last day."""
    found = report(app, "account", account_id=account_id, **period)
    of_line = [line for line in sheet_lines(app, period["end_date"]) if line["account_id"] == account_id]
    assert Decimal(found["total"]) == total(of_line)
    assert total(found["steps"]) == total(found["parts"]) == Decimal(found["total"])
    for part in found["parts"]:
        mine = [step for step in found["steps"] if step["source_currency"] == part["source_currency"]]
        assert total(mine, "native_amount") == Decimal(part["native_amount"])
    return found


def position_of(app, day: str, compare_to: str) -> dict[str, dict]:
    """The groups, held against the net assets of the sheets of both days."""
    found = report(app, "position", as_of_date=day, compare_to=compare_to)
    groups = {of["key"]: of for of in found["groups"]}
    signed = sum(Decimal(of["amount"]) * (-1 if key == "debts" else 1) for key, of in groups.items())
    now, was = (report(app, "balance-sheet", as_of_date=at) for at in (day, compare_to))
    assert signed == Decimal(found["net_assets"]) == Decimal(now["net_assets"])
    if found["change"] is not None:
        assert Decimal(found["change"]) == Decimal(now["net_assets"]) - Decimal(was["net_assets"])
    return groups


def statement_lines(found: dict) -> list[dict]:
    return [*found["income"], *found["expenses"]]


def check_categories(app, period: dict) -> None:
    """Every node of the statement: its entries come to the lines that stand on it or under it."""
    found = report(app, "income-statement", **period)
    parents = {of["key"]: of["parent"] for of in found["nodes"]}

    def under(line: dict, key: str) -> bool:
        at = line["node"]
        while at and at != key:
            at = parents.get(at)
        return at == key or line["category"] == key

    for key in {*parents, *(line["category"] for line in statement_lines(found) if line["category"])}:
        of = report(app, "income-statement/category", category=key, **period)
        expected = total([line for line in statement_lines(found) if under(line, key)])
        assert Decimal(of["total"]) == total(of["items"]) == expected, key


def check_exchange(app, period: dict) -> list[dict]:
    found = report(app, "income-statement/exchange", **period)
    assert Decimal(found["total"]) == Decimal(report(app, "income-statement", **period)["exchange_gain"])
    assert total(found["items"]) == Decimal(found["total"])
    assert "other" not in [of["kind"] for of in found["items"]], found
    return found["items"]


@pytest.mark.uc("UC-30")
def test_each_breakdown_of_months_with_gaps_adds_up_to_its_figure(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    work(**model.settings)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    assert set(position_of(app, "2026-04-30", "2025-12-31")) == {
        "property", "investments", "cash", "debts", "other", "in_transit",
    }  # fmt: skip
    close(app, "2025-12-31", "2")
    close(app, "2026-01-30", "2.5")
    close(app, "2026-04-29", "3")
    april = export(
        "Dollar account of", "444-555-666", "2026-04-01", "2026-04-30", "400.00", "390.00",
        "2026-04-07,ZB TRADING,-10.00",
    )  # fmt: skip
    upload_all(app, read_files, FILES | {"april.csv": april})

    accounts = {of["source_currency"]: of["account_id"] for of in sheet_lines(app, "2026-04-30")}
    home = account_of(app, accounts["SGD"], PERIOD)
    assert home["number_ending"] == "2333"
    # 1000 before, the rows of January and March, 370 gone in February, and 10 that March does not add up by.
    by_kind: dict[str, Decimal] = {}
    for step in home["steps"]:
        by_kind[step["kind"]] = by_kind.get(step["kind"], 0) + Decimal(step["amount"])
        assert step["file_id"] is not None or step["kind"] == "unexplained", step
    assert by_kind == {"opening": 1000, "movement": 1845, "unexplained": -370, "statement_gap": 10}
    assert Decimal(home["total"]) == 2485
    # Later, the balance of the end of March is what April starts from, and no file of April holds the account.
    carried = account_of(app, accounts["SGD"], {"start_date": "2026-04-01", "end_date": "2026-04-30"})
    assert [(of["kind"], Decimal(of["amount"])) for of in carried["steps"]] == [("carried", 2485)]

    dollars = account_of(app, accounts["USD"], PERIOD)
    kinds = [of["kind"] for of in dollars["steps"]]
    assert "rates" in kinds and "unexplained" in kinds and "revaluation" not in kinds, dollars
    assert Decimal(dollars["total"]) == 390 * 3

    groups = position_of(app, "2026-04-30", "2026-01-31")
    assert Decimal(groups["cash"]["amount"]) == 2485 + 390 * 3
    assert groups["cash"]["carried_from"] == "2026-03-31"
    assert position_of(app, "2025-06-30", "2025-05-31")["cash"]["change"] is None

    gaps = report(app, "gaps", **PERIOD)
    cards = {(of["number_ending"], tuple(of["months"])): of for of in gaps["items"]}
    february = cards["2333", ("2026-02",)]
    (part,) = february["parts"]
    said = [Decimal(part[name]) for name in ("balance_before", "balance_after", "native_amount", "amount")]
    assert said == [1870, 1500, -370, -370]
    (part,) = cards["5666", ("2026-02", "2026-03")]["parts"]
    assert [Decimal(part[name]) for name in ("balance_before", "balance_after", "native_amount")] == [440, 400, -40]
    assert Decimal(gaps["total"]) == sum(abs(Decimal(of["amount"])) for of in gaps["items"] if of["amount"])
    sizes = [abs(Decimal(of["amount"])) for of in gaps["items"] if of["amount"]]
    assert sizes == sorted(sizes, reverse=True)

    days, statements = (
        report(app, "income-statement/category", category=name, **PERIOD)
        for name in ("UNEXPLAINED", "UNEXPLAINED_ON_STATEMENTS")
    )
    assert Decimal(days["total"]) == total(days["unexplained"]) == total(gaps["items"]) == -370 - 40 * 3
    assert Decimal(statements["total"]) == 10
    income = report(app, "income-statement", **PERIOD)
    apart = Decimal(income["unexplained"]), Decimal(income["statement_difference"])
    assert apart == (Decimal(days["total"]), Decimal(statements["total"]))

    check_categories(app, PERIOD)
    items = check_exchange(app, PERIOD)
    assert [(of["kind"], of["account_id"]) for of in items] == [("account", accounts["USD"])]

    # In another currency the same holds: each figure is read in the currency that it is asked in.
    seen = report(app, "position", as_of_date="2026-04-30", compare_to="2026-01-31", currency="USD")
    sheet = report(app, "balance-sheet", as_of_date="2026-04-30", currency="USD")
    assert (seen["currency"], Decimal(seen["net_assets"])) == ("USD", Decimal(sheet["net_assets"]))

    days = dict(PERIOD)
    for path, params, status in (
        ("account", days | {"account_id": NOBODY}, 404),
        ("income-statement/category", days | {"category": "nowhere"}, 404),
        ("gaps", {"start_date": "2026-02-01", "end_date": "2026-01-31"}, 422),
        ("position", {"as_of_date": "2026-01-31", "compare_to": "2026-02-28"}, 422),
    ):
        assert app.get(f"/reports/{path}", params=params).status_code == status, path
    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.get("/reports/gaps", params=days).json()["items"] == []
    assert other.get("/reports/account", params=days | {"account_id": accounts["SGD"]}).status_code == 404


@pytest.mark.uc("UC-30")
def test_an_exchange_and_typed_things_in_another_currency_are_each_a_source_of_the_gain(
    start, sign_in, work, model, read_files
):
    model.says("Dollar account of", LAYOUT | {"currency": "USD"})
    model.says("Home account of", LAYOUT)
    model.judges = judged_as({"TRANSFER TO HOME": "TRANSFER", "TRANSFER FROM DOLLARS": "TRANSFER"})
    app = sign_in(start())
    work(**model.settings)
    for day, rate in (("2025-12-31", "1.3"), ("2026-01-29", "1.35"), ("2026-01-30", "1.4"), ("2026-02-27", "1.5")):
        close(app, day, rate)
    days = ("2026-01-01", "2026-02-28")
    sent = export("Dollar account of", "777-888-999", *days, "500.00", "400.00", "2026-01-30,TRANSFER TO HOME,-100.00")
    got = export("Home account of", "444-555-666", *days, "200.00", "336.00", "2026-02-02,TRANSFER FROM DOLLARS,136.00")
    files = upload_all(app, read_files, {"dollars.csv": sent, "home.csv": got})
    for body in (
        {"kind": "tax_payable", "name": "Invented levy", "currency": "USD", "value": "100", "day": "2025-12-31"},
        {"kind": "property_value", "name": "Invented flat", "currency": "SGD", "value": "5000", "day": "2026-01-01"},
        {"kind": "property_value", "name": "Invented flat", "currency": "SGD", "value": "5200", "day": "2026-02-01"},
    ):
        assert app.put("/valuations", json=body).status_code == 204

    january = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
    groups = position_of(app, "2026-01-31", "2026-01-01")
    assert [Decimal(groups[key]["amount"]) for key in ("in_transit", "debts", "property")] == [140, 140, 5000]
    for period in (january, {"start_date": "2026-02-01", "end_date": "2026-02-28"}):
        items = check_exchange(app, period)
        assert {"account", "asset"} <= {of["kind"] for of in items}, items
        check_categories(app, period)
    both = {"start_date": "2026-01-01", "end_date": "2026-02-28"}
    assert "conversion" in {of["kind"] for of in check_exchange(app, both)}
    (flat,) = [of["account_id"] for of in sheet_lines(app, "2026-02-28") if of["name"].startswith("Invented flat")]
    steps = account_of(app, flat, {"start_date": "2026-02-01", "end_date": "2026-02-28"})["steps"]
    assert [(of["kind"], Decimal(of["amount"])) for of in steps] == [("opening", 5000), ("revaluation", 200)]
    for line in sheet_lines(app, "2026-02-28"):
        account_of(app, line["account_id"], both)
    # A thing that was added and then given a value is one line: what was booked of it, then what the value changed.
    cottage = {"kind": "property", "name": "Invented cottage", "currency": "SGD", "quantity": "1", "price": "800"}
    assert app.post("/assets", json=cottage | {"day": "2026-01-10"}).status_code == 201
    value = {"kind": "property_value", "name": "Invented cottage", "currency": "SGD", "value": "1000"}
    assert app.put("/valuations", json=value | {"day": "2026-02-10"}).status_code == 204
    (added,) = [of for of in sheet_lines(app, "2026-02-28") if of["name"].startswith("Invented cottage")]
    for start in ("2026-01-01", "2026-02-01"):
        found = account_of(app, added["account_id"], {"start_date": start, "end_date": "2026-02-28"})
        assert ([of["kind"] for of in found["steps"]], len(found["parts"])) == (["opening", "revaluation"], 1)
    position_of(app, "2026-02-28", "2026-01-01")
    for period in (january, both):
        check_exchange(app, period)
    # Each side of a transfer is from the file of its own account.
    for number, file in (("8999", "dollars.csv"), ("5666", "home.csv")):
        (line,) = [of for of in sheet_lines(app, "2026-02-28") if of["name"] == number]
        (moved,) = [of for of in account_of(app, line["account_id"], both)["steps"] if of["kind"] == "movement"]
        assert moved["file_id"] == files[file]["id"], moved


@pytest.mark.uc("UC-32")
def test_a_line_of_securities_is_what_was_there_and_what_its_value_changed_by(start, sign_in, work, model, read_files):
    model.says("Holdings of", HOLDINGS)
    app = sign_in(start())
    work(**model.settings)
    lists = {
        f"{month}.csv": (
            f"Holdings of,555-000-1111,As of,{day}\n"
            "Symbol,Name,Units,Price,Market Value,Currency\n"
            f"QZX,Quartz Index Fund,10,{price},{value},SGD\n"
        ).encode()
        for month, day, price, value in (
            ("march", "2026-03-31", "500.00", "5000.00"),
            ("april", "2026-04-30", "520.00", "5200.00"),
        )
    }
    upload_all(app, read_files, lists)

    (line,) = sheet_lines(app, "2026-04-30")
    april = {"start_date": "2026-04-01", "end_date": "2026-04-30"}
    steps = account_of(app, line["account_id"], april)["steps"]
    assert [(of["kind"], Decimal(of["amount"])) for of in steps] == [("opening", 5000), ("revaluation", 200)]
    groups = position_of(app, "2026-04-30", "2026-03-31")
    assert (Decimal(groups["investments"]["amount"]), Decimal(groups["investments"]["change"])) == (5200, 200)


def card(month: str, last: str, opening: str, closing: str) -> bytes:
    return (
        f"Invented Card export,Opening,{opening},Closing,{closing}\n"
        f"From,2026-{month}-01,To,2026-{month}-{last}\n"
        "Date,Details,Amount\n"
        f"2026-{month}-09,BOOKSHOP HARBOUR,-50.00\n"
    ).encode()


@pytest.mark.uc("UC-30")
def test_of_a_debt_the_steps_are_of_what_is_owed_and_a_gap_is_of_what_it_takes(start, sign_in, work, model, read_files):
    model.says("Invented Card export", MERIDIAN_LAYOUT)
    model.judges = judged_as({"BOOKSHOP HARBOUR": "EDUCATION"})
    app = sign_in(start())
    work(**model.settings)
    # 50 owed at the end of January and 80 before March: February made it 30 more.
    files = {"january.csv": card("01", "31", "0.00", "-50.00"), "march.csv": card("03", "31", "-80.00", "-130.00")}
    upload_all(app, read_files, files)

    (line,) = sheet_lines(app, "2026-04-30")
    steps = account_of(app, line["account_id"], PERIOD)["steps"]
    assert [(of["kind"], Decimal(of["amount"])) for of in steps if of["kind"] != "opening"] == [
        ("movement", 50),
        ("unexplained", 30),
        ("movement", 50),
    ]
    groups = position_of(app, "2026-04-30", "2026-01-31")
    assert (Decimal(groups["debts"]["amount"]), Decimal(groups["debts"]["change"])) == (130, 80)
    cards = {tuple(of["months"]): of["parts"][0] for of in report(app, "gaps", **PERIOD)["items"]}
    february = [cards["2026-02",][name] for name in ("balance_before", "balance_after", "native_amount")]
    assert [Decimal(of) for of in february] == [50, 80, -30]
    # No file says anything after April: what it would explain is not known.
    assert (cards["2026-04",]["balance_after"], cards["2026-04",]["native_amount"]) == (None, None)
    check_categories(app, PERIOD)
