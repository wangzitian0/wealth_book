"""Two files of one account that give a payment another day or amount: it counts once when the model is sure or a person
says so, twice until then, and two payments that are alike stay two. Every name, number and figure is invented."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_judged import sure_of, until
from test_to_confirm import LAYOUT, export, open_points, upload_all

ACCOUNT = ("Everyday account of", "777-100-200")
# The bank's statement of the month books the dentist a day later, and words the line another way, than the export that
# was taken in the middle of it.
MONTH = export(
    *ACCOUNT, "2026-01-01", "2026-01-31", "1000.00", "875.50",
    "2026-01-11,NORTHSIDE DENTAL CLINIC,-120.00",
    "2026-01-20,MAPLE CAFE,-4.50",
)  # fmt: skip
EARLY = export(*ACCOUNT, "2026-01-01", "2026-01-15", "1000.00", "880.00", "2026-01-10,NORTHSIDE DENTAL,-120.00")
FILES = {"month.csv": MONTH, "early.csv": EARLY}
ONCE, TWICE = Decimal("124.50"), Decimal("244.50")


def judges(payers: list[dict]) -> list[dict]:
    return [{"index": of["index"], "category": "DINING", "why": "as printed"} for of in payers]


def spent(app) -> Decimal:
    found = report(app, "income-statement", start_date="2026-01-01", end_date="2026-01-31")
    return Decimal(found["total_expenses"])


def pairs(app) -> list[dict]:
    return [of for of in open_points(app) if of["kind"] == "same"]


def dentist(app) -> list[dict]:
    items = app.get("/transactions", params={"limit": 100}).json()["items"]
    found = [app.get(f"/transactions/{of['id']}").json() for of in items]
    return [of for of in found if any("DENTAL" in each["text"] for each in of["evidence"])]


def say(app, transaction_id: str, **change) -> None:
    said = app.post(f"/transactions/{transaction_id}/words", json=change)
    assert said.status_code == 204, said.text


@pytest.fixture
def begin(start, sign_in, work, model, read_files):
    model.judges = judges
    model.says(ACCOUNT[0], LAYOUT)
    app = sign_in(start())
    work(**model.settings)

    def upload(*names: str):
        for name in names:
            upload_all(app, read_files, {name: FILES[name]})
        booked(app)
        return app

    return upload


@pytest.mark.uc("UC-11")
@pytest.mark.parametrize("order", [("month.csv", "early.csv"), ("early.csv", "month.csv")])
def test_a_pair_that_the_model_is_sure_of_counts_once_in_any_order_and_can_be_taken_apart(begin, model, order):
    model.matches = sure_of("NORTHSIDE DENTAL", "NORTHSIDE DENTAL CLINIC")
    app = begin(*order)
    until(lambda: spent(app) == ONCE)
    assert not pairs(app)
    (one,) = dentist(app)
    assert (one["day"], sorted(of["text"] for of in one["evidence"])) == (
        "2026-01-10",
        ["NORTHSIDE DENTAL", "NORTHSIDE DENTAL CLINIC"],
    )
    marked = [of["reason"] for of in app.get("/resolutions").json()["items"] if of["reason"].startswith("judged")]
    assert marked == ["judged by the model: the same seller"] * 2

    say(app, one["id"], aspect="alone")
    assert spent(app) == TWICE and len(dentist(app)) == 2
    assert not pairs(app)  # the person has said: not asked again


@pytest.mark.uc("UC-11")
def test_a_pair_that_the_model_is_not_sure_of_is_asked_once_and_the_answer_can_be_taken_back(begin, model):
    model.matches = sure_of("NORTHSIDE DENTAL", "NORTHSIDE DENTAL CLINIC", sure=False)
    app = begin("month.csv", "early.csv")
    until(lambda: model.match_questions and pairs(app))
    assert spent(app) == TWICE  # both count until it is said
    period = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
    listed = app.get("/reports/packages/status", params=period)
    assert listed.status_code == 200, listed.text
    assert "same" in [of["kind"] for of in listed.json()["open_points"]]
    (point,) = pairs(app)
    (line,) = point["movements"]
    assert {point["name"], line["text"]} == {"NORTHSIDE DENTAL", "NORTHSIDE DENTAL CLINIC"}

    say(app, point["transaction_id"], aspect="pair", row_id=line["row_id"], same=True)
    assert (spent(app), pairs(app)) == (ONCE, [])
    (one,) = dentist(app)
    (act,) = one["changes"]
    undone = app.post(f"/transactions/{one['id']}/undo", json={"act": act["id"]})
    assert undone.status_code == 204, undone.text
    assert spent(app) == TWICE
    (point,) = pairs(app)

    (line,) = point["movements"]
    say(app, point["transaction_id"], aspect="pair", row_id=line["row_id"], same=False)
    assert (spent(app), pairs(app)) == (TWICE, [])
    asked = len(model.match_questions)
    # Read again, the files say the same: what was said holds, and nobody is asked a second time.
    for of in app.get("/files").json()["items"]:
        assert app.post(f"/files/{of['id']}/reading").status_code == 202
    booked(app)
    assert (spent(app), pairs(app), len(model.match_questions)) == (TWICE, [], asked)


@pytest.mark.uc("UC-11")
def test_two_payments_that_are_alike_in_one_file_are_never_asked_about_nor_joined(begin, model, read_files):
    model.matches = lambda records: [{"index": of["index"], "line": 1, "sure": True} for of in records]
    app = begin()
    coffees = export(
        *ACCOUNT, "2026-01-01", "2026-01-31", "1000.00", "991.00",
        "2026-01-05,MAPLE CAFE,-4.50",
        "2026-01-06,MAPLE CAFE,-4.50",
    )  # fmt: skip
    upload_all(app, read_files, {"coffees.csv": coffees})
    booked(app)
    assert spent(app) == 9
    # A second export lists both again: each is one with its own row, and the two stay two.
    upload_all(app, read_files, {"again.csv": coffees.replace(b"1000.00,Closing,991.00", b"1000.00,Closing,991.00,")})
    booked(app)
    assert (spent(app), pairs(app), model.match_questions) == (9, [], [])
