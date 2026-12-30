"""Home with the three statements of a period, and from a figure of them to where it is from: the line, its entries,
the source rows, and the file as it was sent.

The household uploads its statements and its export, which overlap. Every expected row and file is one of the ledger
(`common.testing.household_ledger`).
"""

import io
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import household_books as books
import pytest
from PIL import Image
from test_csv import upload
from test_holdings import STATEMENTS as BROKER
from test_holdings import judges as broker_judges
from test_holdings import picture
from test_statements import FILES, reader, reading_of

from common.testing.household_ledger import balance_sheet_key, expected_reports

LEDGER = books.LEDGER
SENT = {f"{name}.pdf": content for name, content in FILES.items()} | books.CSV_FILES
END = LEDGER.end.isoformat()
PERIOD = {"start_date": LEDGER.start.isoformat(), "end_date": END}


def printed_in(row) -> set[tuple]:
    """Each file that lists this row of the ledger, with the day, the words and the amount as that file prints them."""
    return {
        (statement.filename, listed.day.isoformat(), text, "in" if listed.amount > 0 else "out", abs(listed.amount))
        for statement in LEDGER.statements
        if statement.filename in SENT
        for listed, text in LEDGER.listed(statement)
        if (listed.account, listed.day, listed.amount) == (row.account, row.day, row.amount)
    }


def rows_named(entry: dict) -> set[tuple]:
    return {
        (
            source["file_name"],
            source["row"]["date"],
            source["row"]["text"],
            source["row"]["direction"],
            Decimal(source["row"]["amount"]),
        )
        for source in entry["sources"]
    }


def behind(app, report: str, line: dict, days: dict) -> list[dict]:
    """The entries of a line. They add up to it."""
    of_account = {"account_id": line.get("account_id"), "currency": line["source_currency"]}
    wanted = {"line_id": line["line_id"]} if "line_id" in line else of_account
    if line.get("holdings"):
        wanted["holdings"] = True
    found = app.get(f"/reports/{report}/entries", params={**days, **wanted})
    assert found.status_code == 200, found.text
    found = found.json()
    assert found["currency"] == line["source_currency"]
    assert (
        Decimal(found["total"]) == Decimal(line["native_amount"]) == sum(Decimal(of["amount"]) for of in found["items"])
    )
    return found["items"]


def assert_home_shows_the_period(app) -> None:
    """The three statements of March are those of their own pages. Net assets changed by what the ledger says."""
    march, end_of_february = {"start_date": "2026-03-01", "end_date": END}, date(2026, 2, 28)
    home = app.get("/reports/overview", params=march)
    assert home.status_code == 200, home.text
    home = home.json()
    assert home["balance_sheet"] == books.report(app, "balance-sheet", as_of_date=END)
    assert home["income_statement"] == books.report(app, "income-statement", **march)
    assert home["cash_flow"] == books.report(app, "cash-flow", **march)

    truth = expected_reports(LEDGER)
    worth, before = (truth[balance_sheet_key(day), "net worth"] for day in (LEDGER.end, end_of_february))
    assert Decimal(home["balance_sheet"]["net_assets"]) == worth
    assert home["change_since"] == end_of_february.isoformat()
    assert Decimal(home["change_in_net_assets"]) == worth - before
    made, income = (Decimal(home["income_statement"][key]) for key in ("net_income", "total_income"))
    assert Decimal(home["savings_rate"]) == (made * 100 / income).quantize(Decimal("0.01"), ROUND_HALF_UP)

    # "All" starts on the first day of the books. What they open with is no change.
    first = app.get("/reports/coverage", params={"as_of_date": END}).json()["first_day"]
    assert first == LEDGER.start.isoformat()
    assert app.get("/reports/overview", params={"start_date": first, "end_date": END}).json()["change_since"] == first

    # Before the books begin there is nothing to compare.
    assert app.get("/reports/coverage", params={"as_of_date": "2025-01-31"}).json() == {"first_day": None}
    empty = app.get("/reports/overview", params={"start_date": "2025-01-01", "end_date": "2025-01-31"}).json()
    assert (empty["change_since"], empty["change_in_net_assets"], empty["savings_rate"]) == (None, None, None)


@pytest.mark.uc("UC-40", "UC-48")
def test_a_figure_leads_to_its_source_rows_and_to_the_file_as_it_was_sent(
    start, sign_in, work, model, read_files, rates
):
    model.sees = reader(reading_of)
    books.a_model_of_the_books(model)
    rates.closes["USDSGD"] = str(LEDGER.rates["USD"])
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    for name, content in SENT.items():
        upload(app, name, content)
    read_files(app)
    books.booked(app)
    assert_home_shows_the_period(app)

    sheet = books.report(app, "balance-sheet", as_of_date=END)
    income = books.report(app, "income-statement", **PERIOD)
    flow = books.report(app, "cash-flow", **PERIOD)
    rows = {row["id"]: row for row in app.get("/source-rows", params={"limit": 5000}).json()["items"]}
    sent = {}  # the bytes of each file that an entry names

    def check_files(entries: list[dict]) -> None:
        for entry in entries:
            assert entry["sources"], entry
            for source in entry["sources"]:
                if source["row"] is not None:
                    assert source["row"] == rows[source["row"]["id"]] and source["row"]["file_id"] == source["file_id"]
                if source["file_name"] not in sent:
                    content = app.get(f"/files/{source['file_id']}/content")
                    assert content.status_code == 200
                    sent[source["file_name"]] = content.content
                assert sent[source["file_name"]] == SENT[source["file_name"]], source["file_name"]

    # Every line of the three statements has its entries, and each entry names a file that comes back as sent.
    for report, days, sections in (
        ("balance-sheet", {"as_of_date": END}, (sheet["assets"], sheet["liabilities"], sheet["equity"])),
        ("income-statement", PERIOD, (income["income"], income["expenses"])),
        ("cash-flow", PERIOD, (flow["lines"],)),
    ):
        for line in [line for section in sections for line in section]:
            check_files(behind(app, report, line, days))

    # The whole chain of one figure of the income statement: what was spent on groceries.
    groceries = next(line for line in income["expenses"] if line["name"] == "Expense - Groceries")
    spent = [row for row in LEDGER.rows if row.category == "GROCERIES"]
    assert Decimal(groceries["amount"]) == -sum(row.amount for row in spent)
    entries = behind(app, "income-statement", groceries, PERIOD)
    assert sorted(entry["day"] for entry in entries) == sorted(row.day.isoformat() for row in spent)
    assert sorted(map(sorted, map(rows_named, entries))) == sorted(sorted(printed_in(row)) for row in spent)
    # One of them is listed by a monthly statement and by the later export: both are named.
    assert max(len(entry["sources"]) for entry in entries) == 2

    # A balance: the account in dollars, from the balance that its first statement prints and from each movement.
    dollars = next(line for line in sheet["assets"] if line["source_currency"] == "USD" and not line["holdings"])
    assert Decimal(dollars["native_amount"]) == LEDGER.balance("citi_usd", LEDGER.end)
    entries = behind(app, "balance-sheet", dollars, {"as_of_date": END})
    (opening,) = [entry for entry in entries if entry["memo"] == "Opening balance"]
    assert [(source["file_name"], source["row"]) for source in opening["sources"]] == [
        ("citibank-usd-2026-01.pdf", None)
    ]
    moved = [row for row in LEDGER.rows if row.account == "citi_usd"]
    assert sorted(map(sorted, map(rows_named, [e for e in entries if e is not opening]))) == sorted(
        sorted(printed_in(row)) for row in moved
    )

    # What the broker holds has no entry: each security is from the latest statement that lists it.
    (securities,) = [line for line in sheet["assets"] if line["holdings"]]
    listing = max(
        (of for of in LEDGER.statements if of.account == "moomoo" and of.filename in SENT), key=lambda of: of.end
    )
    held = behind(app, "balance-sheet", securities, {"as_of_date": END})
    assert sorted(Decimal(of["amount"]) for of in held) == sorted(of.market_value for of in listing.positions)
    assert {of["entry_id"] for of in held} == {None}
    assert {(source["file_name"], source["row"]) for of in held for source in of["sources"]} == {
        (listing.filename, None)
    }

    # A line of the holdings has one security behind it, not all that its account holds.
    lines = books.report(app, "holdings", as_of_date=END)["holdings"]
    assert len(lines) == len(listing.positions) > 1
    for line in lines:
        query = {"account_id": line["account_id"], "currency": line["currency"], "as_of_date": END}
        found = app.get("/reports/holdings/entries", params=query | {"security": line["symbol"]}).json()
        assert Decimal(found["total"]) == Decimal(line["value"]), line
        (entry,) = found["items"]
        assert entry["memo"].startswith(line["symbol"]) and Decimal(entry["amount"]) == Decimal(line["value"])
        assert [source["file_name"] for source in entry["sources"]] == [listing.filename]
    nothing = app.get("/reports/holdings/entries", params=query | {"security": "NO SUCH"})
    assert (nothing.status_code, nothing.json()["error_id"]) == (404, "not_found")

    # A line of the cash flow: a repayment of the card stands under the labels of what it paid, and all of it leads to
    # the rows that the card's statements print for the repayments.
    repaid = [row for row in LEDGER.rows if (row.account, row.category) == ("uob_card", "CARD_REPAYMENT")]
    of_repayments = [printed_in(row) for row in repaid]  # what the card's statements print of each
    behind_lines = [(line, behind(app, "cash-flow", line, PERIOD)) for line in flow["lines"]]
    paid_card = [
        (line, entry)
        for line, entries in behind_lines
        for entry in entries
        if any(rows <= rows_named(entry) for rows in of_repayments)  # beside the bank's row of the same money
    ]
    assert all(any(rows <= rows_named(entry) for _, entry in paid_card) for rows in of_repayments)
    assert sum(Decimal(entry["amount"]) for _, entry in paid_card) == -sum(row.amount for row in repaid)
    to_card = paid_card[0][0]

    # A line that the report of these days does not have is not there.
    for report, params in (
        ("balance-sheet", {"account_id": groceries["account_id"], "currency": "SGD", "as_of_date": END}),
        ("income-statement", {"account_id": groceries["account_id"], "currency": "USD", **PERIOD}),
        ("income-statement", {"account_id": groceries["account_id"], "currency": "SGD", "end_date": "2025-01-31"}),
        ("cash-flow", {"line_id": to_card["line_id"], "start_date": "2026-04-01", "end_date": "2026-04-30"}),
    ):
        refused = app.get(f"/reports/{report}/entries", params=params)
        assert (refused.status_code, refused.json()["error_id"]) == (404, "not_found"), (report, params)


@pytest.mark.uc("UC-48")
def test_every_line_beside_holdings_still_adds_up(start, sign_in, work, model, read_files):
    """A list of holdings takes the place of what was paid for them: the entries of a line do too."""
    model.sees = lambda pictures: BROKER[Image.open(io.BytesIO(pictures[0])).width]
    model.judges = broker_judges
    app = sign_in(start())
    work(**model.settings)
    for width in BROKER:
        upload(app, f"pelican-{width}.png", picture(width))
    read_files(app)
    books.booked(app)

    for day in ("2026-03-31", "2026-04-30", "2026-05-31"):
        sheet = books.report(app, "balance-sheet", as_of_date=day)
        for line in (*sheet["assets"], *sheet["liabilities"], *sheet["equity"]):
            assert behind(app, "balance-sheet", line, {"as_of_date": day}), line
    # In April only the purchase since the list of March stands at what was paid.
    sheet = books.report(app, "balance-sheet", as_of_date="2026-04-30")
    (at_cost,) = [line for line in sheet["assets"] if line["name"] == "Investments"]
    (bought,) = behind(app, "balance-sheet", at_cost, {"as_of_date": "2026-04-30"})
    assert (bought["memo"], Decimal(bought["amount"])) == ("BUY A17U 100", 270)
    # A security of one user is behind no line of another.
    held = books.report(app, "holdings", as_of_date="2026-04-30")["holdings"][0]
    query = {"account_id": held["account_id"], "currency": held["currency"], "security": held["symbol"]}
    query["as_of_date"] = "2026-04-30"
    assert app.get("/reports/holdings/entries", params=query).status_code == 200
    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    refused = other.get("/reports/holdings/entries", params=query)
    assert (refused.status_code, refused.json()["error_id"]) == (404, "not_found")
