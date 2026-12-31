"""What is open after an upload, and what a person says back to it. The exports are invented; every figure is their
arithmetic."""

import time
from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload

LAYOUT = {
    "header_line": 2,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "in",
    "currency": "SGD",
    "account_cell": [0, 1],
    "balances": [
        {"kind": "opening", "cell": [1, 5], "date_cell": [1, 1]},
        {"kind": "closing", "cell": [1, 7], "date_cell": [1, 3]},
    ],
}


def export(account: str, number: str, start: str, end: str, opening: str, closing: str, *rows: str) -> bytes:
    lines = [f"{account},{number}", f"From,{start},To,{end},Opening,{opening},Closing,{closing}", "Date,Details,Amount"]
    return "\n".join([*lines, *rows, ""]).encode()


JANUARY = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "1000.00", "1870.00",
    "2026-01-05,PAY ACME,1000.00",
    "2026-01-09,QR 7F3K,-40.00",
    "2026-01-12,XK 4471,-90.00",
)  # fmt: skip
# February is in no file: 1870 became 1500. The rows of March reach 2475, and the file prints 2485.
MARCH = export(
    "Everyday account of", "111-222-333", "2026-03-01", "2026-03-31", "1500.00", "2485.00",
    "2026-03-05,PAY ACME,1000.00",
    "2026-03-12,XK 4471,-25.00",
)  # fmt: skip
DOLLARS = export(
    "Dollar account of", "444-555-666", "2026-01-01", "2026-01-31", "500.00", "440.00",
    "2026-01-15,ZB TRADING,-60.00",
)  # fmt: skip
FILES = {"january.csv": JANUARY, "march.csv": MARCH, "dollars.csv": DOLLARS}
SAID = {"PAY ACME": "SALARY"}


def judges(payers: list[dict]) -> list[dict]:
    """A model that knows the employer, and says of the rest that no file names what it is."""
    return [{"index": of["index"], "category": SAID.get(of["text"], "TO_CONFIRM"), "why": "printed"} for of in payers]


def a_model_of_these_files(model) -> None:
    model.judges = judges
    model.says("Dollar account of", LAYOUT | {"currency": "USD"})
    model.says("Everyday account of", LAYOUT)


def open_points(app) -> list[dict]:
    found = app.get("/to-confirm")
    assert found.status_code == 200, found.text
    return found.json()["items"]


def upload_all(app, read_files, files: dict[str, bytes]) -> dict[str, dict]:
    """Upload, and wait until every file is read or failed and the books have taken it in."""
    for name, content in files.items():
        upload(app, name, content)
    read_files(app)
    deadline = time.monotonic() + 60
    while True:
        items = app.get("/files", params={"limit": 500}).json()["items"]
        if all(of["booked"] for of in items):
            return {of["name"]: of for of in items}
        assert time.monotonic() < deadline, f"not booked in 60 s: {items}"
        time.sleep(0.2)


@pytest.mark.uc("UC-11")
def test_each_file_has_its_state_and_one_list_says_what_is_open_most_money_first(
    start, sign_in, work, model, read_files
):
    a_model_of_these_files(model)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    assert open_points(app) == []
    rate = {"currency": "USD", "day": "2025-12-31", "rate": "2"}
    assert app.put("/exchange-rates", json=rate).status_code == 204

    files = upload_all(app, read_files, FILES | {"broken.pdf": b"%PDF-1.4 and nothing more"})

    states = {name: (of["stage"], of["reason"] is None) for name, of in files.items()}
    assert states == {name: ("read", True) for name in FILES} | {"broken.pdf": ("failed", False)}
    reason = files["broken.pdf"]["reason"]
    found = open_points(app)
    # The file that could not be read, then by the money in the base currency: 370, 60 dollars, 115, 40 and 10.
    assert [(of["kind"], of["name"], of["currency"], of["amount"], of["base_amount"]) for of in found] == [
        ("file", "broken.pdf", None, None, None),
        ("difference", "2333", "SGD", "370.0000", "370.0000"),
        ("payer", "ZB TRADING", "USD", "60.0000", "120.0000"),
        ("payer", "XK 4471", "SGD", "115.0000", "115.0000"),
        ("payer", "QR 7F3K", "SGD", "40.0000", "40.0000"),
        ("difference", "2333", "SGD", "10.0000", "10.0000"),
    ]
    broken, gap, _, payer, _, rows_short = found
    assert (broken["reason"], broken["file_id"]) == (reason, files["broken.pdf"]["id"])
    assert (gap["gap_from"], gap["gap_to"], gap["money_in"]) == ("2026-01-31", "2026-03-01", False)
    assert (gap["file_id"], rows_short["file_id"]) == (files["march.csv"]["id"],) * 2
    assert (rows_short["day"], rows_short["gap_from"], rows_short["money_in"]) == ("2026-03-31", None, True)
    assert [(of["day"], Decimal(of["amount"]), of["file_id"]) for of in payer["movements"]] == [
        ("2026-01-12", 90, files["january.csv"]["id"]),
        ("2026-03-12", 25, files["march.csv"]["id"]),
    ]

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert open_points(other) == []


@pytest.mark.uc("UC-14")
def test_a_file_that_does_not_add_up_is_booked_and_says_what_it_leaves_open(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)

    found = upload_all(app, read_files, {"march.csv": MARCH})["march.csv"]

    # The file is read and booked all the same, and says by how much its rows fall short of what it prints.
    assert (found["stage"], found["booked"], found["reason"]) == ("read", True, None)
    [reading] = app.get(f"/files/{found['id']}/readings").json()["items"]
    assert [of["difference"] for of in reading["accounts"]] == ["10.0000"]
    [short] = [of for of in open_points(app) if of["kind"] == "difference"]
    assert (short["amount"], short["day"], short["money_in"], short["file_id"]) == (
        "10.0000",
        "2026-03-31",
        True,
        found["id"],
    )
    # Its rows are in the reports, the account ends with what the file prints, and the rest stands to confirm.
    march = {"start_date": "2026-03-01", "end_date": "2026-03-31"}
    income = report(app, "income-statement", **march)
    lines = {of["name"]: (Decimal(of["amount"]), of["confirmed"]) for of in income["income"] + income["expenses"]}
    assert {name: amount for name, (amount, _) in lines.items()} == {
        "Income - Salary": 1000,
        "Expense - To Confirm": 25,
    }
    # The 10 that the statement does not add up to is apart from income and spending.
    apart = [(of["name"], Decimal(of["amount"])) for of in income["statement_difference_of"]]
    assert (Decimal(income["statement_difference"]), apart, income["unexplained_of"]) == (10, [("2333", 10)], [])
    sheet = report(app, "balance-sheet", as_of_date=march["end_date"])
    assert (sheet["is_balanced"], {of["name"]: Decimal(of["amount"]) for of in sheet["assets"]}) == (
        True,
        {"2333": 2485},
    )
    balances = next(
        of for of in report(app, "quality", as_of_date=march["end_date"])["parts"] if of["part"] == "balances"
    )
    assert (balances["points"], balances["of"], balances["open"]) == (15, 25, 1)


@pytest.mark.uc("UC-11")
def test_a_payer_that_is_still_being_sorted_is_not_asked_about(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    model.holds = 1  # the reading of the first file gets no answer for a while
    app = sign_in(start())
    work(**model.settings)
    upload(app, "march.csv", MARCH)
    deadline = time.monotonic() + 60
    while not model.prompts:
        assert time.monotonic() < deadline
        time.sleep(0.1)
    upload(app, "january.csv", JANUARY)
    while not any(of["booked"] for of in app.get("/files").json()["items"]):
        assert time.monotonic() < deadline
        time.sleep(0.2)

    assert app.get("/journal-entries").json()["items"]  # January is in the books, and nobody was asked yet
    assert open_points(app) == []

    model.released.set()
    read_files(app)
    booked(app)
    assert [of["name"] for of in open_points(app) if of["kind"] == "payer"] == ["XK 4471", "QR 7F3K"]


def payers(app) -> dict[str, dict]:
    """Each payer of the list by its name and category."""
    found = app.get("/payers")
    assert found.status_code == 200, found.text
    return {(of["name"], of["category"]): of for of in found.json()["items"]}


def say(app, row_id: str, category: str | None, *, for_payer: bool = False, account: str | None = None) -> None:
    word = {"row_id": row_id, "category": category, "for_payer": for_payer, "account": account}
    said = app.put("/judgements", json={"items": [word]})
    assert said.status_code == 204, said.text


def spent_and_earned(app) -> dict[str, Decimal]:
    """Each line of the income statement of the first half year, with what it is in its own currency."""
    found = report(app, "income-statement", start_date="2026-01-01", end_date="2026-06-30")
    return {line["name"]: Decimal(line["amount"]) for line in found["income"] + found["expenses"]}


# After March: a salary and one more payment to the payer that the person names.
APRIL = export(
    "Everyday account of", "111-222-333", "2026-04-01", "2026-04-30", "2485.00", "3467.00",
    "2026-04-05,PAY ACME,1000.00",
    "2026-04-20,XK 4471,-18.00",
)  # fmt: skip


def unknown(app) -> list[tuple]:
    """The payers of the open list, in its order: the name and the money."""
    return [(of["name"], Decimal(of["amount"])) for of in open_points(app) if of["kind"] == "payer"]


@pytest.mark.uc("UC-18", "UC-21")
def test_a_persons_word_on_a_payer_or_a_row_wins_and_stays_when_the_books_are_worked_out_again(
    start, sign_in, work, model, read_files
):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY, "march.csv": MARCH})
    assert unknown(app) == [("XK 4471", 115), ("QR 7F3K", 40)]  # the most money first
    offered = {of["code"]: of["side"] for of in app.get("/categories").json()["items"]}
    assert (offered["SALARY"], offered["UTILITIES"], offered["TRANSFER"]) == ("in", "out", "either")
    assert "TO_CONFIRM" not in offered
    filed = payers(app)
    assert [(key, of["amount"], len(of["movements"]), of["by_person"]) for key, of in filed.items()] == [
        (("PAY ACME", "SALARY"), "2000.0000", 2, False),
        (("XK 4471", "TO_CONFIRM"), "115.0000", 2, False),
        (("QR 7F3K", "TO_CONFIRM"), "40.0000", 1, False),
    ]

    # For all rows of a payer, also over what the model said, and for one row alone.
    say(app, filed["XK 4471", "TO_CONFIRM"]["row_id"], "UTILITIES", for_payer=True)
    say(app, filed["PAY ACME", "SALARY"]["row_id"], "SALES", for_payer=True)
    march = payers(app)["XK 4471", "UTILITIES"]["movements"][-1]
    assert march["day"] == "2026-03-12"
    say(app, march["row_id"], "DINING")
    assert unknown(app) == [("QR 7F3K", 40)]
    said = {"Income - Sales": 2000, "Expense - Utilities": 90, "Expense - Dining": 25, "Expense - To Confirm": 40}
    assert spent_and_earned(app) == said

    # A later file, and the books in another base currency and back: the words stay, and the new rows follow them.
    upload_all(app, read_files, {"april.csv": APRIL})
    later = said | {"Income - Sales": 3000, "Expense - Utilities": 108}
    assert spent_and_earned(app) == later
    for currency in ("USD", "SGD"):
        assert app.patch("/settings", json={"base_currency": currency}).status_code == 200
    assert spent_and_earned(app) == later
    filed = payers(app)
    assert [(key, of["amount"], of["by_person"]) for key, of in filed.items()] == [
        (("PAY ACME", "SALES"), "3000.0000", True),
        (("XK 4471", "UTILITIES"), "108.0000", True),
        (("QR 7F3K", "TO_CONFIRM"), "40.0000", False),
        (("XK 4471", "DINING"), "25.0000", True),
    ]
    assert [of["by_person"] for of in filed["XK 4471", "DINING"]["movements"]] == [True]
    assert [of["by_person"] for of in filed["XK 4471", "UTILITIES"]["movements"]] == [False, False]

    # Taken back: the row follows its payer again, then the payer is to confirm again and is in the open list.
    say(app, filed["XK 4471", "DINING"]["movements"][0]["row_id"], None)
    say(app, payers(app)["XK 4471", "UTILITIES"]["row_id"], None, for_payer=True)
    assert spent_and_earned(app)["Expense - To Confirm"] == 40 + 133
    assert unknown(app) == [("XK 4471", 133), ("QR 7F3K", 40)]


@pytest.mark.uc("UC-18", "UC-21")
def test_an_answer_that_is_taken_back_leaves_what_the_model_had_said(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    salary = payers(app)["PAY ACME", "SALARY"]
    questions = len(model.questions)

    # The person answers, changes the answer, and then takes it back.
    say(app, salary["row_id"], "SALES", for_payer=True)
    say(app, salary["row_id"], "GRANTS", for_payer=True)
    assert spent_and_earned(app)["Income - Grants and Donations"] == 1000
    say(app, salary["row_id"], None, for_payer=True)

    assert payers(app)["PAY ACME", "SALARY"] == salary
    assert spent_and_earned(app)["Income - Salary"] == 1000
    assert [of["name"] for of in open_points(app) if of["kind"] == "payer"] == ["XK 4471", "QR 7F3K"]
    assert len(model.questions) == questions  # it was not asked again


@pytest.mark.uc("UC-18")
def test_one_movement_that_two_files_list_has_one_word(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    first = payers(app)["XK 4471", "TO_CONFIRM"]["movements"][0]
    say(app, first["row_id"], "DINING")

    # Another export of the last weeks of January words the same payment differently. The answer is still found.
    again = export(
        "Everyday account of", "111-222-333", "2026-01-12", "2026-01-31", "1960.00", "1870.00",
        "2026-01-12,CARD XK 4471,-90.00",
    )  # fmt: skip
    upload_all(app, read_files, {"january-again.csv": again})
    [dining] = [of for of in payers(app).values() if of["category"] == "DINING"]
    assert (dining["name"], dining["amount"], len(dining["movements"])) == ("CARD XK 4471", "90.0000", 1)
    assert spent_and_earned(app)["Expense - Dining"] == 90

    say(app, dining["movements"][0]["row_id"], None)
    assert "Expense - Dining" not in spent_and_earned(app)


# February goes on where January ends: one more payment to the payer that January names too.
FEBRUARY = export(
    "Everyday account of", "111-222-333", "2026-02-01", "2026-02-28", "1870.00", "1845.00",
    "2026-02-12,XK 4471,-25.00",
)  # fmt: skip


@pytest.mark.uc("UC-23")
def test_many_answers_are_given_at_once_and_the_list_clears(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2025-12-31", "rate": "2"}).status_code == 204
    upload_all(app, read_files, {"january.csv": JANUARY, "february.csv": FEBRUARY, "dollars.csv": DOLLARS})
    found = {of["name"]: of for of in open_points(app)}
    assert [(name, len(of["movements"])) for name, of in found.items()] == [
        ("ZB TRADING", 1),
        ("XK 4471", 2),
        ("QR 7F3K", 1),
    ]

    def words(*given: tuple[str, str, bool]) -> dict:
        return {"items": [{"row_id": row, "category": category, "for_payer": every} for row, category, every in given]}

    answers = [
        (found["XK 4471"]["row_id"], "UTILITIES", True),
        (found["ZB TRADING"]["row_id"], "SHOPPING", True),
        (found["QR 7F3K"]["movements"][0]["row_id"], "DINING", False),
    ]
    # One row that is not there: nothing of the list is kept.
    refused = app.put("/judgements", json=words(*answers, ("00000000-0000-0000-0000-000000000000", "DINING", False)))
    assert (refused.status_code, refused.json()["error_id"]) == (404, "not_found")
    assert len(open_points(app)) == 3

    assert app.put("/judgements", json=words(*answers)).status_code == 204
    assert open_points(app) == []
    assert spent_and_earned(app) == {
        "Income - Salary": 1000,
        "Expense - Utilities": 115,
        "Expense - Shopping": 120,
        "Expense - Dining": 40,
    }


@pytest.mark.uc("UC-22")
def test_an_account_that_is_not_there_yet_is_made_while_answering(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})

    def held() -> dict[str, tuple]:
        """Each account of the books by its name: its type, what it is, and its balance."""
        return {
            of["name"]: (of["type"], of["nature"], sum(Decimal(balance["amount"]) for balance in of["balances"]))
            for of in app.get("/accounts").json()["items"]
        }

    def named() -> dict[str, list[str]]:
        return {of["code"]: of["accounts"] for of in app.get("/categories").json()["items"] if of["accounts"]}

    assert "Storage unit" not in held() and named() == {}
    rows = {of["name"]: of["row_id"] for of in open_points(app)}
    say(app, rows["XK 4471"], "HOUSING", for_payer=True, account=" Storage unit ")
    say(app, rows["QR 7F3K"], "INVESTMENT_TRADE", account="Club share")

    assert open_points(app) == []
    assert (held()["Storage unit"], held()["Club share"]) == (("expense", None, 90), ("asset", "investment", 40))
    assert named() == {"HOUSING": ["Storage unit"], "INVESTMENT_TRADE": ["Club share"]}
    assert spent_and_earned(app) == {"Income - Salary": 1000, "Storage unit": 90}
    flow = report(app, "cash-flow", start_date="2026-01-01", end_date="2026-01-31")
    assert [(of["description"], Decimal(of["amount"])) for of in flow["lines"] if "Investing" in of["description"]] == [
        ("Investing › Investment trades", -40)
    ]

    # The next file of the payer goes to the account that was made, also after the books are worked out again.
    upload_all(app, read_files, {"february.csv": FEBRUARY})
    assert app.patch("/settings", json={"base_currency": "SGD"}).status_code == 200
    assert held()["Storage unit"] == ("expense", None, 115)
    assert [(of["name"], of["account"]) for of in payers(app).values() if of["account"]] == [
        ("XK 4471", "Storage unit"),
        ("QR 7F3K", "Club share"),
    ]

    # Only what can have an account takes one, and it has a name.
    for category, account in (("TRANSFER", "Elsewhere"), ("HOUSING", "  "), (None, "Elsewhere")):
        word = {"row_id": rows["QR 7F3K"], "category": category, "account": account}
        assert app.put("/judgements", json={"items": [word]}).status_code == 422, word

    # Taken back, the account that nothing names any more is gone.
    say(app, payers(app)["XK 4471", "HOUSING"]["row_id"], None, for_payer=True)
    assert "Storage unit" not in held() and named() == {"INVESTMENT_TRADE": ["Club share"]}


@pytest.mark.uc("UC-20")
def test_an_answer_is_used_for_later_files_and_less_is_left_to_confirm(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})

    def left() -> tuple[Decimal, Decimal]:
        """Of the spending of the books: how much is to confirm, and how much there is."""
        found = report(app, "income-statement", start_date="2026-01-01", end_date="2026-06-30")
        waiting = sum(Decimal(of["amount"]) for of in found["expenses"] if not of["confirmed"])
        return waiting, Decimal(found["total_expenses"])

    assert left() == (130, 130)
    say(app, payers(app)["XK 4471", "TO_CONFIRM"]["row_id"], "UTILITIES", for_payer=True)
    assert left() == (40, 130)

    # The next month's payment to that payer is not asked about, and the share that is to confirm falls again.
    upload_all(app, read_files, {"february.csv": FEBRUARY})
    assert left() == (40, 155)
    assert unknown(app) == [("QR 7F3K", 40)]
    assert payers(app)["XK 4471", "UTILITIES"]["amount"] == "115.0000"


@pytest.mark.uc("UC-30", "UC-46")
def test_the_unexplained_of_the_cash_flow_opens_to_what_it_is_made_of(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    files = upload_all(app, read_files, {"january.csv": JANUARY, "march.csv": MARCH})
    days = {"start_date": "2026-01-01", "end_date": "2026-03-31"}
    flow = report(app, "cash-flow", **days)
    # February is in no file, and March does not add up to what it prints by 10.
    figures = flow["cash_bridge"]
    assert (Decimal(figures["unexplained"]), Decimal(figures["statement_difference"])) == (-370, 10)

    found = app.get("/reports/cash-flow/entries", params=days | {"line_id": "unexplained"})

    assert found.status_code == 200, found.text
    behind = found.json()
    assert (behind["currency"], Decimal(behind["total"])) == ("SGD", -370)
    (only,) = behind["items"]
    assert (Decimal(only["amount"]), only["memo"]) == (-370, "Balance that no statement row explains")
    assert [of["file_id"] for of in only["sources"]] == [files["march.csv"]["id"]]


# Names no account and no bank, and its balances go on with none of the books.
NAMELESS = export(
    "Nameless export of", "", "2026-03-01", "2026-03-31", "50.00", "42.00", "2026-03-09,HILL BAKERY,-8.00"
)


def of_each_account(app) -> dict[str, list[tuple[str, Decimal]]]:
    """The accounts that files are of, by name: the balance in each currency."""
    return {
        of["name"]: [(each["currency"], Decimal(each["amount"])) for each in of["balances"]]
        for of in app.get("/accounts").json()["items"]
        if of["file_ids"]
    }


@pytest.mark.uc("UC-11", "UC-16")
def test_a_file_that_names_nothing_does_not_replace_the_balance_of_an_account(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    model.says("Nameless export of", LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})

    upload_all(app, read_files, {"nameless.csv": NAMELESS})

    # It is one account more, and the person is asked whether it is.
    assert of_each_account(app) == {"2333": [("SGD", 1870)], "Unnamed account": [("SGD", 42)]}
    assert [of["name"] for of in open_points(app) if of["kind"] == "which_account"] == ["nameless.csv"]


@pytest.mark.uc("UC-11")
def test_another_base_currency_converts_the_amounts_of_a_file_that_names_no_currency(
    start, sign_in, work, model, read_files
):
    a_model_of_these_files(model)
    model.says("Plain account of", {key: value for key, value in LAYOUT.items() if key != "currency"})
    app = sign_in(start())
    work(**model.settings)
    plain = export("Plain account of", "777-000-111", "2026-01-01", "2026-01-31", "300.00", "260.00",
                   "2026-01-09,QR 7F3K,-40.00")  # fmt: skip
    upload_all(app, read_files, {"plain.csv": plain})
    assert of_each_account(app) == {"0111": [("SGD", 260)]}  # the base currency of the upload was taken

    assert app.patch("/settings", json={"base_currency": "USD"}).status_code == 200
    rate = {"currency": "SGD", "day": "2025-12-31", "rate": "0.5"}
    assert app.put("/exchange-rates", json=rate).status_code == 204

    assert of_each_account(app) == {"0111": [("SGD", 260)]}
    sheet = report(app, "balance-sheet", as_of_date="2026-01-31")
    assert (sheet["currency"], Decimal(sheet["total_assets"])) == ("USD", 130)
    [asked] = [of for of in open_points(app) if of["kind"] == "currency"]
    assert asked["currency"] == "SGD"


@pytest.mark.uc("UC-18", "UC-21")
def test_an_employer_that_writes_the_month_in_each_payment_is_one_payer(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    model.says("Pay account of", LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    pay = export("Pay account of", "888-000-222", "2026-01-01", "2026-03-31", "0.00", "3000.00",
                 "2026-01-25,SALARY NOVA FREIGHT PTE LTD JAN,1000.00",
                 "2026-02-25,SALARY NOVA FREIGHT PTE LTD FEB,1000.00",
                 "2026-03-25,SALARY NOVA FREIGHT PTE LTD MARCH 2026,1000.00")  # fmt: skip
    upload_all(app, read_files, {"pay.csv": pay})

    [asked] = [of for of in open_points(app) if of["kind"] == "payer"]
    assert (Decimal(asked["amount"]), len(asked["movements"])) == (3000, 3)
    say(app, asked["movements"][0]["row_id"], "SALARY", for_payer=True)
    assert spent_and_earned(app) == {"Income - Salary": 3000}

    # After "to", a month is who was paid: two people are two payers.
    sent = export("Pay account of", "888-000-222", "2026-04-01", "2026-04-30", "3000.00", "2970.00",
                  "2026-04-02,PAYNOW TO JUNE,-10.00",
                  "2026-04-03,PAYNOW TO JAN,-20.00")  # fmt: skip
    upload_all(app, read_files, {"april.csv": sent})
    names = sorted(of["name"] for of in open_points(app) if of["kind"] == "payer")
    assert names == ["PAYNOW TO JAN", "PAYNOW TO JUNE"]
