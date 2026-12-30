"""A payer is judged once. A person can have the model judge the payers again; what they said themselves stays. The
exports are those of the list of what is open."""

import time

import pytest
from conftest import Breaks
from test_to_confirm import FILES, a_model_of_these_files, payers, say, upload_all

BETTER = {"PAY ACME": "OTHER_INCOME", "ZB TRADING": "SHOPPING", "XK 4471": "DINING", "QR 7F3K": "GROCERIES"}


def categories(app) -> dict[str, tuple[str, bool]]:
    return {point["name"]: (point["category"], point["by_person"]) for point in payers(app).values()}


def judged_again(app) -> dict:
    asked = app.post("/payers/judging")
    assert asked.status_code == 202 and asked.json()["running"], asked.text
    deadline = time.monotonic() + 60
    while (state := app.get("/payers/judging").json())["running"]:
        assert time.monotonic() < deadline, "still judging after 60 s"
        time.sleep(0.2)
    return state


@pytest.mark.uc("UC-10", "UC-18")
def test_the_payers_are_judged_again_and_what_a_person_said_stays(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    upload_all(app, read_files, FILES)
    row = next(point["row_id"] for point in payers(app).values() if point["name"] == "XK 4471")
    say(app, row, "UTILITIES", for_payer=True)
    assert app.get("/payers/judging").json() == {"running": False, "judged": None}

    model.judges = lambda listed: [
        {"index": of["index"], "category": BETTER[of["text"]], "why": "new"} for of in listed
    ]
    assert judged_again(app) == {"running": False, "judged": 3}

    after = {
        "PAY ACME": ("OTHER_INCOME", False),
        "ZB TRADING": ("SHOPPING", False),
        "XK 4471": ("UTILITIES", True),
        "QR 7F3K": ("GROCERIES", False),
    }
    assert categories(app) == after
    lines = app.get("/reports/income-statement", params={"start_date": "2026-01-01", "end_date": "2026-03-31"}).json()
    assert [of["name"] for of in lines["income"]] == ["Income - Other"], "the reports follow the new judgement"

    # A model that does not answer changes nothing.
    model.judges = lambda listed: Breaks("[")
    assert judged_again(app) == {"running": False, "judged": 0}
    assert categories(app) == after

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.get("/payers/judging").json() == {"running": False, "judged": None}


@pytest.mark.uc("UC-18")
def test_a_person_turns_the_classification_off_and_names_every_payer(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    assert app.get("/settings").json()["ai_classification"] is True
    off = app.patch("/settings", json={"ai_classification": False})
    assert off.status_code == 200 and off.json()["ai_classification"] is False, off.text

    upload_all(app, read_files, FILES)

    assert model.questions == []
    assert {category for category, _ in categories(app).values()} == {"TO_CONFIRM"}
    row = next(point["row_id"] for point in payers(app).values() if point["name"] == "PAY ACME")
    say(app, row, "SALARY", for_payer=True)
    assert categories(app)["PAY ACME"] == ("SALARY", True)
    assert judged_again(app) == {"running": False, "judged": 0} and model.questions == []

    assert app.patch("/settings", json={"ai_classification": True}).status_code == 200
    assert judged_again(app) == {"running": False, "judged": 3} and model.questions
