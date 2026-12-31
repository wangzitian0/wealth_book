"""A person teaches the app where the money of a payee belongs, and the model judges again what a new label or a changed
category touches. The exports are invented; every figure is their arithmetic."""

import time

import pytest
from test_person_words import say as say_of
from test_tags import add_label, answers_labels, filed, identity, listed, tags
from test_to_confirm import JANUARY, MARCH, a_model_of_these_files, payers, say, upload_all

OF_JANUARY = {"start": "2026-01-01", "end": "2026-01-31"}
OF_MARCH = {"start": "2026-03-01", "end": "2026-03-31"}


def booked_as(app, memo: str, days: dict) -> list[str]:
    """The categories that the movement of that memo is booked under."""
    (found,) = [of for of in app.get("/transactions", params=days).json()["items"] if of["memo"] == memo]
    return [line["category"] for line in found["lines"] if line["category"]]


def rules(app) -> list[dict]:
    found = app.get("/payee-rules")
    assert found.status_code == 200, found.text
    return found.json()["items"]


def judged(app) -> list[dict]:
    """Wait until the model is done judging, and give what it moved."""
    deadline = time.monotonic() + 60
    while (found := app.get("/tags").json())["judging"]:
        assert time.monotonic() < deadline, "the model did not end its judging"
        time.sleep(0.2)
    return found["judged"]


def of_category(category: str):
    """A model that files the money of a category under the first label, and nothing else."""
    return lambda labels, payers: [{"index": of["index"], "label": int(of["category"] == category)} for of in payers]


@pytest.mark.uc("UC-18")
def test_a_rule_for_a_payee_labels_a_later_payment_and_a_single_change_survives_it(
    start, sign_in, work, model, read_files
):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    assert rules(app) == []

    say(app, payers(app)["XK 4471", "TO_CONFIRM"]["row_id"], "UTILITIES", for_payer=True)
    (rule,) = rules(app)
    assert (rule["payee"], rule["money_in"], rule["category"]) == ("XK", False, "UTILITIES")
    january = identity(app, "XK 4471")
    say_of(app, january, "category", category="DINING")  # this one payment was a meal

    upload_all(app, read_files, {"march.csv": MARCH})
    assert booked_as(app, "XK 4471", OF_MARCH) == ["UTILITIES"]  # the rule, on a later statement
    assert booked_as(app, "XK 4471", OF_JANUARY) == ["DINING"]

    # A new word for the payee: what was said of the one payment still holds.
    say(app, payers(app)["XK 4471", "UTILITIES"]["row_id"], "SHOPPING", for_payer=True)
    assert booked_as(app, "XK 4471", OF_MARCH) == ["SHOPPING"]
    assert booked_as(app, "XK 4471", OF_JANUARY) == ["DINING"]

    # Said for the whole payee on that payment itself, it is the latest word on it too.
    say_of(app, january, "category", category="HOUSING", for_payer=True)
    assert booked_as(app, "XK 4471", OF_JANUARY) == booked_as(app, "XK 4471", OF_MARCH) == ["HOUSING"]

    # Undoing a rule brings back what was said before it, and then what the model said.
    for left in (["SHOPPING"], ["UTILITIES"], []):
        (rule,) = rules(app)
        assert app.delete(f"/payee-rules/{rule['id']}").status_code == 204
        assert [of["category"] for of in rules(app)] == left
    assert booked_as(app, "XK 4471", OF_MARCH) == ["TO_CONFIRM"]
    assert app.delete(f"/payee-rules/{rule['id']}").status_code == 404


@pytest.mark.uc("UC-53")
def test_a_new_label_moves_old_money_says_how_many_and_undo_puts_it_back(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    project = tags(app)["Projects"]
    say_of(app, identity(app, "XK 4471"), "tag", group_id=project, tag_ids=[])  # a person says: none
    assert judged(app) == []

    model.labels = answers_labels({"QR 7F3K": "孩子", "XK 4471": "孩子"})
    child = add_label(app, "孩子", project)

    (run,) = judged(app)
    assert (run["tag_id"], run["moved"]) == (child, 1)  # not the one that the person spoke of
    assert filed(app, "QR 7F3K")["Projects"] == (["孩子"], "model")
    assert filed(app, "XK 4471")["Projects"] == ([], "person")

    # The model is asked again for another category and says the same: the first judging can still be taken back.
    say(app, payers(app)["QR 7F3K", "TO_CONFIRM"]["row_id"], "DINING", for_payer=True)
    assert [of["id"] for of in judged(app)] == [run["id"]] and len(model.label_questions) == 2

    assert app.post(f"/tags/judged/{run['id']}/undo").status_code == 204
    assert filed(app, "QR 7F3K")["Projects"] == ([], "")
    assert filed(app, "XK 4471")["Projects"] == ([], "person")
    assert judged(app) == [] and child in listed(app)  # the label stays
    assert app.post(f"/tags/judged/{run['id']}/undo").status_code == 404

    # The payers stay answered: a later file does not ask about them again.
    upload_all(app, read_files, {"march.csv": MARCH})
    assert len(model.label_questions) == 2


@pytest.mark.uc("UC-53")
def test_a_changed_category_has_the_labels_of_that_money_judged_again(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    model.labels = of_category("UTILITIES")
    home = add_label(app, "家", tags(app)["Projects"])
    assert judged(app) == [] and filed(app, "XK 4471")["Projects"] == ([], "")

    say(app, payers(app)["XK 4471", "TO_CONFIRM"]["row_id"], "UTILITIES", for_payer=True)
    (run,) = judged(app)
    assert (run["tag_id"], run["moved"]) == (None, 1)
    assert filed(app, "XK 4471")["Projects"] == (["家"], "model")
    # Only the payer whose category changed is asked about.
    _, question = model.label_questions
    assert '"XK 4471"' in question and "QR 7F3K" not in question and "PAY ACME" not in question

    # A word that leaves a payer's category as it was asks nothing.
    say(app, payers(app)["PAY ACME", "SALARY"]["row_id"], "SALARY", for_payer=True)
    assert len(judged(app)) == 1 and len(model.label_questions) == 2

    # A model that does not answer changes nothing, and what the person does while it is asked is no move of it.
    def answers_nothing_while_the_person_works(labels, payers):
        say_of(app, identity(app, "PAY ACME"), "tag", group_id=tags(app)["Projects"], tag_ids=[home])
        return "I cannot tell."

    model.labels = answers_nothing_while_the_person_works
    say(app, payers(app)["XK 4471", "UTILITIES"]["row_id"], "DINING", for_payer=True)
    assert [of["id"] for of in judged(app)] == [run["id"]]
    assert len(model.label_questions) == 3 and filed(app, "PAY ACME")["Projects"] == (["家"], "person")
    assert filed(app, "XK 4471")["Projects"] == (["家"], "model")

    assert app.post(f"/tags/judged/{run['id']}/undo").status_code == 204
    assert filed(app, "XK 4471")["Projects"] == ([], "")

    # "Judge again" asks about every payer, and what it moves can be undone as well.
    model.labels = answers_labels({"QR 7F3K": "家"})
    assert app.post("/payers/judging").status_code == 202
    deadline = time.monotonic() + 60
    while app.get("/payers/judging").json()["running"]:
        assert time.monotonic() < deadline
        time.sleep(0.2)
    (again,) = judged(app)
    assert (again["tag_id"], again["moved"]) == (None, 1)
    assert filed(app, "QR 7F3K")["Projects"] == (["家"], "model")
    assert home in listed(app)
