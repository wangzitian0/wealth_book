"""One account number that keeps two balances apart: what a statement calls each, and one that a statement leaves out.
The statements are invented; every figure is their arithmetic."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_file_page import judged_as, sheets
from test_to_confirm import open_points

NUMBER = "777-888-999"
SAVINGS, DEPOSIT = "Invented Bank 8999 · Savings", "Invented Bank 8999 · Time deposit"


def statement(month_end: str, *balances: dict, total: str | None = None) -> dict:
    said = {"account_total": total, "account_total_currency": "SGD"} if total else {}
    accounts = [of | said for of in balances]
    start = f"{month_end[:8]}01"
    return {"institution": "Invented Bank", "period_start": start, "period_end": month_end, "accounts": accounts}


def balance(name: str, opening: str, closing: str, *rows: tuple[str, str, str, str]) -> dict:
    said = [dict(zip(("date", "description", "amount", "direction"), row, strict=True)) for row in rows]
    of = {"account_number": NUMBER, "name": name, "currency": "SGD", "transactions": said}
    return of | {"opening_balance": opening, "closing_balance": closing}


JANUARY = statement(
    "2026-01-31",
    balance("Savings", "100.00", "105.00", ("2026-01-28", "INTEREST", "5.00", "IN")),
    balance("Time deposit", "500.00", "500.00"),
)
# February lists the savings only. The deposit's money came back to it, or it did not.
MATURED = balance("Savings", "105.00", "605.00", ("2026-02-10", "DEPOSIT MATURED", "500.00", "IN"))
QUIET = balance("Savings", "105.00", "105.00")


@pytest.fixture
def app(start, sign_in, work, model):
    model.judges = judged_as({"INTEREST": "INTEREST", "DEPOSIT MATURED": "TO_CONFIRM"})
    work(**model.settings)
    return sign_in(start())


def read(app, model, said: dict, name: str) -> str:
    model.sees = lambda pictures: said
    file_id = upload(app, name, sheets(name))
    booked(app)
    return file_id


def accounts_of(app) -> dict[str, dict]:
    return {of["name"]: of for of in app.get("/accounts").json()["items"] if of["holder_id"]}


def asked(app, kind: str) -> list[dict]:
    return [of for of in open_points(app) if of["kind"] == kind]


def sheet(app) -> dict:
    found = report(app, "balance-sheet", as_of_date="2026-02-28")
    assert found["is_balanced"], found
    return found


def lines(app) -> dict[str, tuple[Decimal, Decimal, str | None]]:
    """By account: its balance, what of it no record says, and from when it is carried."""
    return {
        of["name"]: (Decimal(of["amount"]), Decimal(of["unexplained"]), of["carried_from"])
        for of in sheet(app)["assets"]
        if of["name"] in (SAVINGS, DEPOSIT)
    }


def answer(app, account_id: str, path: str, **body: object) -> None:
    response = app.post(f"/accounts/{account_id}/{path}", json=body)
    assert response.status_code == 204, response.text


@pytest.mark.uc("UC-03")
def test_a_balance_that_a_statement_leaves_out_is_carried_until_a_person_says(app, model):
    read(app, model, JANUARY, "january.pdf")
    two = accounts_of(app)
    assert set(two) == {SAVINGS, DEPOSIT} and two[SAVINGS]["holder_id"] == two[DEPOSIT]["holder_id"]
    assert asked(app, "omitted") == []  # nothing left out yet
    february = read(app, model, statement("2026-02-28", MATURED), "february.pdf")
    # The next reading was told the names that are known, to keep them.
    assert '"name": "Time deposit"' in model.prompts[-1]

    (point,) = asked(app, "omitted")
    deposit = accounts_of(app)[DEPOSIT]
    assert (point["account_id"], Decimal(point["amount"]), point["day"]) == (deposit["id"], Decimal(500), "2026-02-28")
    # Carried: the money that came back is counted beside the balance until somebody says.
    assert lines(app)[DEPOSIT] == (Decimal(500), Decimal(0), "2026-01-31")
    assert Decimal(sheet(app)["total_assets"]) == Decimal(1105)

    # Still there: kept, and never asked again.
    answer(app, deposit["id"], "omitted", answer="still")
    assert asked(app, "omitted") == [] and accounts_of(app)[DEPOSIT]["left_out"]["state"] == "still"
    assert lines(app)[DEPOSIT] == (Decimal(500), Decimal(0), None)

    # Closed: the money that came in on the other balance is the deposit coming back, not new money.
    answer(app, deposit["id"], "omitted", answer="closed")
    assert lines(app)[DEPOSIT] == (Decimal(0), Decimal(0), None)
    assert Decimal(sheet(app)["total_assets"]) == Decimal(605)
    (moved,) = [
        of
        for of in app.get("/transactions").json()["items"]
        if any(line["account_id"] == deposit["id"] for line in of["lines"])
    ]
    assert (moved["how"], moved["transfer"], moved["day"]) == ("transfer", True, "2026-02-10")
    found = report(app, "income-statement", start_date="2026-02-01", end_date="2026-02-28")
    assert Decimal(found["total_income"]) == Decimal(found["total_expenses"]) == 0
    (came,) = [of["id"] for of in app.get("/source-rows").json()["items"] if of["text"] == "DEPOSIT MATURED"]
    said = app.get("/book-rows", params={"file_id": february}).json()["items"]
    assert {of["row_id"]: of["transfer"] and of["transfer"]["account"] for of in said}[came] == DEPOSIT

    # Taken back: asked again, and the rows are as they were.
    answer(app, deposit["id"], "omitted", answer=None)
    assert len(asked(app, "omitted")) == 1
    assert Decimal(sheet(app)["total_assets"]) == Decimal(1105)


@pytest.mark.uc("UC-03")
def test_a_currency_of_a_number_that_a_statement_leaves_out_is_asked_about_once(app, model):
    def month(last: str, *ends: tuple[str, str]) -> dict:
        balances = [{"currency": code, "opening": amount, "closing": amount} for code, amount in ends]
        one = {"account_number": NUMBER, "balances": balances, "transactions": []}
        return statement(last, one)

    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2025-12-31", "rate": "7"}).status_code == 204
    read(app, model, month("2026-01-31", ("SGD", "1000.00"), ("USD", "200.00")), "january.pdf")
    read(app, model, month("2026-02-28", ("SGD", "1000.00")), "february.pdf")
    (point,) = asked(app, "omitted")
    assert (point["currency"], Decimal(point["amount"]), point["day"]) == ("USD", Decimal(200), "2026-02-28")
    assert Decimal(sheet(app)["total_assets"]) == 2400

    answer(app, point["account_id"], "omitted", answer="still")
    read(app, model, month("2026-03-31", ("SGD", "1000.00")), "march.pdf")
    assert asked(app, "omitted") == []
    found = report(app, "balance-sheet", as_of_date="2026-03-31")
    assert (found["is_balanced"], Decimal(found["total_assets"])) == (True, 2400)


@pytest.mark.uc("UC-03")
def test_a_closed_balance_whose_money_came_nowhere_is_unexplained(app, model):
    read(app, model, JANUARY, "january.pdf")
    read(app, model, statement("2026-02-28", QUIET), "february.pdf")
    deposit = accounts_of(app)[DEPOSIT]
    answer(app, deposit["id"], "omitted", answer="closed")
    assert lines(app)[DEPOSIT] == (Decimal(0), Decimal(-500), None)
    assert Decimal(sheet(app)["total_assets"]) == Decimal(105)


@pytest.mark.uc("UC-03")
@pytest.mark.parametrize(("total", "state", "assets"), [("605.00", "closed", 605), ("1105.00", "still", 1105)])
def test_a_total_over_the_number_says_what_became_of_a_balance(app, model, total, state, assets):
    read(app, model, JANUARY, "january.pdf")
    read(app, model, statement("2026-02-28", MATURED, total=total), "february.pdf")
    deposit = accounts_of(app)[DEPOSIT]
    assert asked(app, "omitted") == []  # the statement says it: there is nothing to ask
    assert (deposit["left_out"]["state"], deposit["left_out"]["by_total"]) == (state, True)
    assert Decimal(sheet(app)["total_assets"]) == assets
    refused = app.post(f"/accounts/{deposit['id']}/omitted", json={"answer": "still"})
    assert refused.status_code == 422, refused.text


@pytest.mark.uc("UC-03")
def test_a_balance_under_a_new_name_is_filed_by_its_figures_and_asked_about(app, model):
    read(app, model, JANUARY, "january.pdf")
    renamed = statement("2026-02-28", QUIET, balance("Fixed deposit", "500.00", "500.00"))
    read(app, model, renamed, "february.pdf")
    # Its opening is the deposit's last closing: one balance, under the newer name, and not confirmed.
    fixed = "Invented Bank 8999 · Fixed deposit"
    found = accounts_of(app)
    assert set(found) == {SAVINGS, fixed} and not found[fixed]["confirmed"]
    assert [(of["name"], of["how"]) for of in found[fixed]["statements"]] == [
        ("Fixed deposit", "continues"),
        ("Time deposit", "new"),
    ]
    (point,) = asked(app, "filing")
    assert (point["account_id"], point["balance_name"], point["reason"]) == (
        found[fixed]["id"],
        "Fixed deposit",
        "continues",
    )

    # No, open another one: no line changes, only which account each statement is filed under.
    rows = app.get("/source-rows").json()["items"]
    answer(app, found[fixed]["id"], "filing", name="Fixed deposit", answer="apart")
    apart = accounts_of(app)
    assert set(apart) == {SAVINGS, DEPOSIT, fixed} and apart[fixed]["confirmed"]
    assert app.get("/source-rows").json()["items"] == rows
    assert asked(app, "filing") == []
    assert [of["account_id"] for of in asked(app, "omitted")] == [apart[DEPOSIT]["id"]]  # the old one is not listed

    # Taken back, and said to be the same one.
    answer(app, apart[fixed]["id"], "filing", name="Fixed deposit", answer=None)
    assert set(accounts_of(app)) == {SAVINGS, fixed} and len(asked(app, "filing")) == 1
    answer(app, accounts_of(app)[fixed]["id"], "filing", name="Fixed deposit", answer="same")
    assert accounts_of(app)[fixed]["confirmed"] and asked(app, "filing") == []


@pytest.mark.uc("UC-03")
def test_two_balances_of_a_number_are_merged_and_taken_apart_again(app, model):
    read(app, model, JANUARY, "january.pdf")
    two = accounts_of(app)
    merged = app.post(f"/accounts/{two[DEPOSIT]['id']}/merge", json={"into_id": two[SAVINGS]["id"]})
    assert merged.status_code == 204, merged.text
    (one,) = accounts_of(app).values()
    assert one["merged_ids"] == [two[DEPOSIT]["id"]] and asked(app, "omitted") == []
    assert app.post(f"/accounts/{two[DEPOSIT]['id']}/unmerge").status_code == 204
    assert set(accounts_of(app)) == {SAVINGS, DEPOSIT}


@pytest.mark.uc("UC-03")
def test_a_number_inside_the_name_of_a_balance_is_cut_to_its_last_four(app, model):
    named = balance("Fixed deposit 0123456789", "500.00", "500.00")
    read(app, model, statement("2026-01-31", balance("Savings", "100.00", "100.00"), named), "january.pdf")
    assert "Invented Bank 8999 · Fixed deposit 6789" in accounts_of(app)
    read(app, model, statement("2026-02-28", QUIET), "february.pdf")
    assert "Fixed deposit 6789" in model.prompts[-1] and "0123456789" not in "".join(model.prompts)


@pytest.mark.uc("UC-03")
def test_a_balance_that_was_closed_stays_closed_when_the_name_is_used_again(app, model):
    read(app, model, JANUARY, "january.pdf")
    read(app, model, statement("2026-02-28", MATURED), "february.pdf")
    deposit = accounts_of(app)[DEPOSIT]
    answer(app, deposit["id"], "omitted", answer="closed")
    # In March a deposit of the same name is opened again with money of the savings.
    savings = balance("Savings", "605.00", "205.00", ("2026-03-02", "DEPOSIT PLACED", "400.00", "OUT"))
    placed = balance("Time deposit", "0.00", "400.00", ("2026-03-02", "PLACEMENT", "400.00", "IN"))
    read(app, model, statement("2026-03-31", savings, placed), "march.pdf")
    assert asked(app, "omitted") == []
    found = report(app, "balance-sheet", as_of_date="2026-03-31")
    of_both = {of["name"]: (Decimal(of["amount"]), Decimal(of["unexplained"])) for of in found["assets"]}
    assert (of_both[SAVINGS], of_both[DEPOSIT]) == ((Decimal(205), Decimal(0)), (Decimal(400), Decimal(0)))
    assert Decimal(found["total_assets"]) == Decimal(605)
    february = report(app, "income-statement", start_date="2026-02-01", end_date="2026-02-28")
    assert Decimal(february["total_income"]) == 0  # the money that came back is still no income
