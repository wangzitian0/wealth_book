"""Accounts that a person makes, names, sorts under one another and deletes. Every name and number is invented."""

from decimal import Decimal

import pytest
from household_books import report
from test_journal import account, bank_account, journal, type_entry
from test_to_confirm import JANUARY, MARCH, a_model_of_these_files, upload_all


def accounts(app) -> dict[str, dict]:
    return {of["name"]: of for of in app.get("/accounts").json()["items"]}


def make(app, name: str, type_: str, **more) -> str:
    made = app.post("/accounts", json={"name": name, "type": type_, "currency": "SGD"} | more)
    assert made.status_code == 201, made.text
    return made.json()["id"]


def change(app, account_id: str, **said):
    return app.patch(f"/accounts/{account_id}", json=said)


def part_of(app, **params) -> dict[str, str | None]:
    """The balance sheet: each account of it and the name of the account that it is part of."""
    sheet = report(app, "balance-sheet", **params)
    assert sheet["is_balanced"]
    lines = [line for part in ("assets", "liabilities", "equity") for line in sheet[part]]
    names = {line["account_id"]: line["name"] for line in lines}
    return {line["name"]: line["parent_id"] and names[line["parent_id"]] for line in lines}


@pytest.mark.uc("UC-03")
def test_a_person_makes_names_and_sorts_accounts(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    bank = bank_account(app)["id"]

    group = make(app, "Savings", "asset")
    jar = make(app, "Rainy day jar", "asset", kind="bank", parent_id=group)
    found = accounts(app)
    assert [(of["name"], of["made"], of["type"], of["nature"]) for of in found.values() if of["made"]] == [
        ("Rainy day jar", True, "asset", "bank"),
        ("Savings", True, "asset", None),
    ]
    assert (found["Rainy day jar"]["parent_id"], found["2333"]["made"]) == (group, False)

    # A kind fits one type of account, and no account is part of itself.
    assert change(app, group, kind="card").status_code == 422
    assert (
        app.post("/accounts", json={"name": "X", "type": "asset", "currency": "SGD", "kind": "card"}).status_code == 422
    )
    assert change(app, group, parent_id=group).status_code == 422
    assert change(app, group, parent_id=jar).status_code == 422
    nowhere = "00000000-0000-0000-0000-000000000001"
    assert change(app, group, parent_id=nowhere).status_code == change(app, nowhere, name="X").status_code == 404

    # An account of a file is renamed and put under another; the report shows the two together.
    assert change(app, bank, name="Everyday", parent_id=group).status_code == 204
    assert (accounts(app)["Everyday"]["id"], accounts(app)["Everyday"]["file_ids"] != []) == (bank, True)
    assert part_of(app, as_of_date="2026-01-31")["Everyday"] == "Savings"
    # What was said holds when the books are worked out again.
    upload_all(app, read_files, {"march.csv": MARCH})
    assert (accounts(app)["Everyday"]["id"], accounts(app)["Everyday"]["parent_id"]) == (bank, group)
    assert change(app, bank, name=None).status_code == 204
    assert accounts(app)["2333"]["parent_id"] == group

    # An account with entries, or one that a file gave rise to, is not deleted. One with nothing on it is, and what
    # was part of it moves up.
    assert (
        type_entry(app, "2026-04-02", "Into the jar", (jar, "debit", "100"), (bank, "credit", "100")).status_code == 201
    )
    for kept in (jar, bank, account(app, "Income - Salary")["id"]):
        assert app.delete(f"/accounts/{kept}").status_code == 409, kept
    money = make(app, "Money", "asset")
    assert change(app, group, parent_id=money).status_code == 204
    assert app.delete(f"/accounts/{group}").status_code == 204
    found = accounts(app)
    moved_up = (found["2333"]["parent_id"], found["Rainy day jar"]["parent_id"])
    assert "Savings" not in found and moved_up == (money, money)
    (entry,) = [of for of in journal(app) if of["typed"]]
    assert app.post(f"/journal-entries/{entry['id']}/void", json={"reason": "No jar"}).status_code == 204
    assert app.delete(f"/accounts/{jar}").status_code == 204
    assert app.delete(f"/accounts/{jar}").status_code == 404
    assert "Rainy day jar" not in accounts(app)


@pytest.mark.uc("UC-03")
def test_what_a_person_says_an_account_is_moves_its_money_in_the_cash_flow(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    broker = make(app, "Broker cash", "asset")
    bought = type_entry(
        app, "2026-02-02", "Sent to the broker", (broker, "debit", "100"), (bank_account(app)["id"], "credit", "100")
    )
    assert bought.status_code == 201, bought.text

    def moved() -> tuple[Decimal, Decimal]:
        summary = report(app, "cash-flow", start_date="2026-02-01", end_date="2026-02-28")["summary"]
        return Decimal(summary["operating_activities"]), Decimal(summary["investing_activities"])

    assert moved() == (-100, 0)
    assert change(app, broker, kind="investment").status_code == 204
    assert moved() == (0, -100)
    assert change(app, broker, kind=None).status_code == 204
    assert moved() == (-100, 0)


# Every kind that a person can say, by the type of account: the activity of the cash that moves against it under the
# US-like and under the HK-like standard, and for an asset its class in the allocation.
KINDS = {
    "asset": {
        "investment": ("investing", "investing", "public_equity"),
        "fund": ("investing", "investing", "public_equity"),
        "restricted_compensation": ("investing", "investing", "restricted_comp"),
        "property": ("investing", "investing", "real_estate"),
        "investment_property": ("investing", "investing", "real_estate"),
        "retirement_and_insurance": ("investing", "investing", "retirement_and_benefit_assets"),
        "receivable": ("investing", "investing", "other"),
        "other_asset": ("investing", "investing", "other"),
        "tax_receivable": ("operating", "operating", "other"),
    },
    "liability": {
        "card": ("financing", "financing"),
        "loan": ("financing", "financing"),
        "mortgage": ("financing", "financing"),
        "tax_payable": ("operating", "operating"),
        "other_liability": ("financing", "financing"),
    },
    "equity": {"owner_equity": ("financing", "financing")},
    "income": {
        "operating_income": ("operating", "operating"),
        "interest_income": ("operating", "investing"),
        "dividend_income": ("operating", "investing"),
        "investment_gain": ("investing", "investing"),
        "fx_gain": ("operating", "operating"),
    },
    "expense": {
        "operating_expense": ("operating", "operating"),
        "interest_expense": ("operating", "financing"),
        "investment_fee": ("investing", "investing"),
        "withholding_tax": ("operating", "operating"),
        "investment_loss": ("investing", "investing"),
        "fx_loss": ("operating", "operating"),
    },
}


@pytest.mark.uc("UC-03")
def test_each_kind_that_a_person_can_say_places_its_account_in_the_cash_flow_and_the_allocation(start, sign_in):
    app = sign_in(start())
    bank = make(app, "Everyday", "asset", kind="bank")
    of_type = {type_: make(app, f"A {type_}", type_) for type_ in KINDS}
    # One movement of cash against each account, each in a month of its own.
    months = dict(zip(KINDS, range(2, 7), strict=True))
    for type_, month in months.items():
        out = type_ in ("asset", "expense")
        lines = [(of_type[type_], "debit" if out else "credit", "100"), (bank, "credit" if out else "debit", "100")]
        assert type_entry(app, f"2026-{month:02}-02", f"With the {type_}", *lines).status_code == 201

    def activity(type_: str) -> str:
        month = months[type_]
        flow = report(app, "cash-flow", start_date=f"2026-{month:02}-01", end_date=f"2026-{month:02}-28")
        (found,) = [of for of in ("operating", "investing", "financing") if flow[of]]
        return found

    def held_as() -> str:
        rows = report(app, "allocation", as_of_date="2026-02-28")["rows"]
        (found,) = [r["asset_class"] for r in rows if "A asset" in [of["name"] for of in r["lines"]]]
        return found

    assert (activity("asset"), held_as()) == ("operating", "other")  # of an account of no kind
    for standard, at in (("personal_us_gaap_like", 0), ("personal_hkfrs_like", 1)):
        assert app.patch("/settings", json={"reporting_standard": standard}).status_code == 200
        for type_, kinds in KINDS.items():
            for kind, expected in kinds.items():
                assert change(app, of_type[type_], kind=kind).status_code == 204, kind
                assert accounts(app)[f"A {type_}"]["nature"] == kind
                assert activity(type_) == expected[at], (standard, kind)
                if type_ == "asset":
                    assert held_as() == expected[2], kind
    # A kind of another type is refused.
    for type_, kind in (("asset", "mortgage"), ("liability", "property"), ("income", "operating_expense")):
        assert change(app, of_type[type_], kind=kind).status_code == 422, kind


@pytest.mark.uc("UC-03")
def test_a_person_gives_an_account_a_code_and_a_description_and_deactivates_it(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    bank = bank_account(app)["id"]

    def said(name: str) -> tuple:
        of = accounts(app)[name]
        return of["code"], of["description"], of["active"]

    make(app, "Old jar", "asset", code="1010", description="Coins for the parking meter")
    assert (said("Old jar"), said("2333")) == (("1010", "Coins for the parking meter", True), (None, None, True))
    jar = accounts(app)["Old jar"]["id"]
    assert change(app, bank, code="1000", description="Where the salary arrives", active=False).status_code == 204
    assert said("2333") == ("1000", "Where the salary arrives", False)
    for too_long in ({"code": "1" * 51}, {"description": "x" * 501}):
        assert change(app, jar, **too_long).status_code == 422, too_long

    # What was said holds when the books are worked out again, and a file of a deactivated account is still booked.
    upload_all(app, read_files, {"march.csv": MARCH})
    assert said("2333") == ("1000", "Where the salary arrives", False)
    assert len(accounts(app)["2333"]["file_ids"]) == 2
    assert part_of(app, as_of_date="2026-03-31")["2333"] is None

    # It is taken into use again, and what a person said is taken back.
    assert change(app, bank, active=True, code=None, description=None).status_code == 204
    assert said("2333") == (None, None, True)
    assert change(app, jar, description="Empty now", active=False).status_code == 204
    assert said("Old jar") == ("1010", "Empty now", False)


@pytest.mark.uc("UC-03")
def test_the_model_suggests_the_kind_of_an_account_that_nobody_knows(start, sign_in, model):
    app = sign_in(start(**model.settings))
    safe = make(app, "Home safe 99887766", "asset")
    make(app, "Flat", "asset")
    study = make(app, "Study money", "liability")
    make(app, "Everyday", "asset", kind="bank")
    make(app, "Fares", "expense")

    def kinds() -> dict[str, str | None]:
        return {name.split()[0]: of["nature"] for name, of in accounts(app).items() if of["type"] != "expense"}

    # While the person has the classification of the AI off, nothing is asked.
    assert app.patch("/settings", json={"ai_classification": False}).status_code == 200
    assert app.post("/accounts/kind-suggestions").json() == {"asked": 0, "suggested": 0}
    assert model.prompts == []
    assert app.patch("/settings", json={"ai_classification": True}).status_code == 200

    # What the model says of an account counts only where it is a kind of its type.
    model.says(
        "Say what each account",
        [{"index": 0, "kind": None}, {"index": 1, "kind": "bank"}, {"index": 2, "kind": "bank"}],
    )
    found = app.post("/accounts/kind-suggestions", timeout=60)
    assert (found.status_code, found.json()) == (200, {"asked": 3, "suggested": 1}), found.text
    assert kinds() == {"Home": "bank", "Flat": None, "Study": None, "Everyday": "bank"}

    def guessed() -> set[str]:
        return {name.split()[0] for name, of in accounts(app).items() if of["kind_guessed"]}

    assert guessed() == {"Home"}  # not what the person said when they made it, and nothing that has no kind
    asked = model.prompts[-1]
    # Only what nobody knows is asked about, and no long number of a name goes out.
    assert "Home safe" in asked and "Flat" in asked and "Study money" in asked
    assert "Everyday" not in asked and "Fares" not in asked and "99887766" not in asked

    # A person's word goes over the suggestion, and taking it back leaves the suggestion.
    assert change(app, safe, kind="investment").status_code == 204
    assert kinds()["Home"] == "investment" and guessed() == set()
    assert change(app, safe, kind=None).status_code == 204
    assert kinds()["Home"] == "bank" and guessed() == {"Home"}

    # What was suggested is not asked again, and the suggestion holds when the books are worked out again.
    model.replies.clear()
    model.says("Say what each account", [{"index": 1, "kind": "loan"}])
    assert app.post("/accounts/kind-suggestions", timeout=60).json() == {"asked": 2, "suggested": 1}
    assert "Home safe" not in model.prompts[-1]
    assert (kinds()["Home"], kinds()["Study"], accounts(app)["Study money"]["id"]) == ("bank", "loan", study)

    # A kind that is no word is no suggestion.
    model.replies.clear()
    model.says("Say what each account", [{"index": 0, "kind": ["bank"]}])
    odd = app.post("/accounts/kind-suggestions", timeout=60)
    assert (odd.status_code, odd.json()) == (200, {"asked": 1, "suggested": 0}), odd.text
    assert kinds()["Flat"] is None

    # Without a model it is said so, and nothing changes.
    silent = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    make(silent, "Tin", "asset")
    refused = silent.post("/accounts/kind-suggestions")
    assert (refused.status_code, refused.json()["detail"]) == (503, "No AI model is set up, so it cannot be asked.")
    assert accounts(silent)["Tin"]["nature"] is None


def test_an_account_is_made_only_in_a_currency_that_exists(start, sign_in):
    app = sign_in(start())
    refused = app.post("/accounts", json={"name": "Jar", "type": "asset", "currency": "zzz"})
    assert (refused.status_code, refused.json()["detail"]) == (422, "That is not a currency code."), refused.text
    assert app.get("/accounts").json()["items"] == []
    make(app, "Jar", "asset", currency="usd")
    assert accounts(app)["Jar"]["currency"] == "USD"


@pytest.mark.uc("UC-03")
def test_an_account_shows_its_latest_entries(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    bank = bank_account(app)["id"]
    jar = make(app, "Rainy day jar", "asset", kind="bank")
    typed = type_entry(app, "2026-02-02", "Into the jar", (jar, "debit", "10"), (bank, "credit", "10"))
    assert typed.status_code == 201, typed.text

    def latest(account_id: str, **params) -> list[str]:
        return [of["memo"] for of in journal(app, account_id=account_id, newest_first=True, **params)]

    assert latest(bank, limit=3) == ["Into the jar", "XK 4471", "QR 7F3K"]
    assert latest(jar) == ["Into the jar"]

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.get("/journal-entries", params={"account_id": bank}).status_code == 404
