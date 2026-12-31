"""A person keeps a tree of labels and files the transactions under it; what they say holds when the files are read
again. The exports are invented; every figure is their arithmetic."""

import time
from decimal import Decimal

import pytest
from household_books import report
from test_person_words import read_again, say, transaction, undo
from test_to_confirm import JANUARY, MARCH, a_model_of_these_files, upload_all


def add_label(app, name: str, parent_id: str) -> str:
    """Add a label, and wait until the model has said which payers it fits."""
    added = app.post("/tags", json={"name": name, "parent_id": parent_id})
    assert added.status_code == 201, added.text
    tag_id = added.json()["id"]
    deadline = time.monotonic() + 60
    while (of := listed(app)[tag_id])["asking"]:
        assert time.monotonic() < deadline, f"the model was not asked about {name}: {of}"
        time.sleep(0.2)
    return tag_id


def listed(app) -> dict[str, dict]:
    found = app.get("/tags")
    assert found.status_code == 200, found.text
    return {of["id"]: of for of in found.json()["items"]}


def tags(app) -> dict[str, str]:
    found = app.get("/tags")
    assert found.status_code == 200, found.text
    return {of["name"]: of["id"] for of in found.json()["items"]}


def filed(app, memo: str, day: str = "2026-01-31") -> dict[str, tuple[list[str], str]]:
    """The labels of the movement of that memo, by group, with who filed it."""
    names = {of["id"]: of["name"] for of in app.get("/tags").json()["items"]}
    (found,) = [of for of in app.get("/transactions", params={"end": day}).json()["items"] if of["memo"] == memo]
    return {names[of["group_id"]]: ([names[tag] for tag in of["tag_ids"]], of["by"]) for of in found["tags"]}


def identity(app, memo: str) -> str:
    (found,) = [
        of for of in app.get("/transactions", params={"end": "2026-01-31"}).json()["items"] if of["memo"] == memo
    ]
    return found["id"]


def answers_labels(chosen: dict[str, str]):
    """A model that files a payer under the label that ends with a name, and none otherwise."""

    def labels(labels: list[str], payers: list[dict]) -> list[dict]:
        number = {path.rsplit(" › ", 1)[-1]: at for at, path in enumerate(labels, 1)}
        return [{"index": of["index"], "label": number.get(chosen.get(of["text"], ""), 0)} for of in payers]

    return labels


@pytest.mark.uc("UC-53")
def test_the_default_labels_follow_the_categories_and_a_person_says_another(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})

    at_first = app.get("/tags").json()["items"]
    assert [of["name"] for of in at_first if of["parent_id"] is None] == ["Use", "Projects"]
    assert all(of["built_in"] for of in at_first)
    assert filed(app, "PAY ACME") == {"Use": (["Salary"], "category"), "Projects": ([], "")}
    assert filed(app, "QR 7F3K") == {"Use": ([], ""), "Projects": ([], "")}  # to confirm: nobody knows
    paid = identity(app, "QR 7F3K")
    say(app, paid, "category", category="DINING")
    assert filed(app, "QR 7F3K")["Use"] == (["Dining"], "category")

    # A label of the person's own, and a person's word over what the category says.
    project = tags(app)["Projects"]
    child = add_label(app, "孩子", project)
    assert (listed(app)[child]["parent_id"], listed(app)[child]["built_in"]) == (project, False)
    say(app, paid, "tag", group_id=project, tag_ids=[child])
    say(app, identity(app, "PAY ACME"), "tag", group_id=tags(app)["Use"], tag_ids=[])
    assert filed(app, "QR 7F3K")["Projects"] == (["孩子"], "person")
    assert filed(app, "PAY ACME")["Use"] == ([], "person")
    assert transaction(app, paid)["changed"] is True
    assert [of["aspect"] for of in transaction(app, paid)["changes"]] == ["category", "tag"]

    read_again(app, read_files)
    paid = identity(app, "QR 7F3K")
    assert filed(app, "QR 7F3K")["Projects"] == (["孩子"], "person")
    assert filed(app, "PAY ACME")["Use"] == ([], "person")

    undo(app, paid)
    assert filed(app, "QR 7F3K")["Projects"] == ([], "")
    say(app, identity(app, "PAY ACME"), "tag", group_id=tags(app)["Use"], reset=True)
    assert filed(app, "PAY ACME")["Use"] == (["Salary"], "category")


@pytest.mark.uc("UC-53")
def test_a_new_label_is_asked_of_the_model_and_is_renamed_and_removed(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    project = tags(app)["Projects"]
    # What a person said is not asked over.
    say(app, identity(app, "XK 4471"), "tag", group_id=project, tag_ids=[])

    model.labels = answers_labels({"QR 7F3K": "孩子", "XK 4471": "孩子"})
    child = add_label(app, "孩子", project)
    assert listed(app)[child]["filed"] == 1
    assert filed(app, "QR 7F3K")["Projects"] == (["孩子"], "model")
    assert filed(app, "XK 4471")["Projects"] == ([], "person")
    (question,) = model.label_questions
    assert "1. Projects › 孩子" in question and '"text": "XK 4471"' in question

    # A file that is read later is asked about the payers that the model has not answered.
    upload_all(app, read_files, {"march.csv": MARCH})
    # Each memo is once in March.
    march = app.get("/transactions", params={"start": "2026-03-01", "end": "2026-03-31"}).json()["items"]
    named = {of["id"]: of["name"] for of in app.get("/tags").json()["items"]}
    of_march = {of["memo"]: [named[tag] for tag in of["tags"][1]["tag_ids"]] for of in march}
    assert of_march["XK 4471"] == ["孩子"], "the model filed this payer: the person spoke of January's movement"
    assert len(model.label_questions) == 1, "no payer of March is new"

    assert app.patch(f"/tags/{child}", json={"name": "娃"}).status_code == 200
    assert filed(app, "QR 7F3K")["Projects"] == (["娃"], "model")
    assert app.post("/tags", json={"name": "娃", "parent_id": project}).status_code == 422
    assert app.delete(f"/tags/{tags(app)['Dining']}").status_code == 422  # the product brings it
    assert app.delete(f"/tags/{child}").status_code == 204
    assert "娃" not in tags(app)
    assert filed(app, "QR 7F3K")["Projects"] == ([], "")

    # A model that does not answer files nothing.
    model.labels = lambda labels, payers: "I cannot tell."
    car = add_label(app, "车", project)
    assert listed(app)[car]["filed"] == 0


def answers_several(chosen: dict[str, list[str]]):
    """A model that files a payer of a group that takes several under the labels that end with these names."""

    def labels(labels: list[str], payers: list[dict]) -> list[dict]:
        number = {path.rsplit(" › ", 1)[-1]: at for at, path in enumerate(labels, 1)}
        return [
            {"index": of["index"], "labels": [number[name] for name in chosen.get(of["text"], [])]} for of in payers
        ]

    return labels


def by_label(app, group_id: str) -> dict[str, Decimal]:
    """The cash flow of January by the labels of a group: what each label took, those of no label left out."""
    found = report(app, "cash-flow", start_date="2026-01-01", end_date="2026-01-31", group_id=group_id)
    return {of["description"]: Decimal(of["amount"]) for of in found["lines"] if of["tag_id"]}


@pytest.mark.uc("UC-53")
def test_a_group_can_take_several_labels_and_then_only_filters(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    project = tags(app)["Projects"]
    assert listed(app)[project]["several"] is False
    changed = app.patch(f"/tags/{project}", json={"several": True})
    assert changed.status_code == 200, changed.text
    assert (changed.json()["several"], changed.json()["name"]) == (True, "Projects")

    model.labels = answers_several({})
    travel = add_label(app, "旅行", project)
    model.labels = answers_several({"QR 7F3K": ["旅行", "孩子"]})
    child = add_label(app, "孩子", project)
    assert filed(app, "QR 7F3K")["Projects"] == (["旅行", "孩子"], "model")
    say(app, identity(app, "XK 4471"), "tag", group_id=project, tag_ids=[child, travel])
    assert filed(app, "XK 4471")["Projects"] == (["孩子", "旅行"], "person")
    assert (listed(app)[child]["filed"], listed(app)[travel]["filed"]) == (2, 2)

    # Such a group adds the same money up twice: it cannot head the cash flow statement.
    period = {"start_date": "2026-01-01", "end_date": "2026-01-31", "group_id": project}
    assert app.get("/reports/cash-flow", params=period).status_code == 422

    assert app.patch(f"/tags/{project}", json={"several": False}).status_code == 200
    assert filed(app, "XK 4471")["Projects"] == (["孩子"], "person")  # one, the first of them
    assert by_label(app, project) == {"孩子": -90, "旅行": -40}
    refused = app.post(
        f"/transactions/{identity(app, 'XK 4471')}/words",
        json={"aspect": "tag", "group_id": project, "tag_ids": [child, travel]},
    )
    assert refused.status_code == 422, refused.text
    # The group of the use of money takes the categories and heads the statement: it takes one.
    assert app.patch(f"/tags/{tags(app)['Use']}", json={"several": True}).status_code == 422
    assert app.patch(f"/tags/{child}", json={"several": True}).status_code == 422


@pytest.mark.uc("UC-53")
def test_each_posting_of_a_split_can_have_its_own_labels(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    project = tags(app)["Projects"]
    home, club = add_label(app, "家", project), add_label(app, "会", project)
    paid = identity(app, "XK 4471")
    assert [of["posting"] for of in transaction(app, paid)["lines"]] == [
        None,
        None,
    ]  # one posting: nothing to tell apart

    shares = [{"category": "DINING", "amount": "60"}, {"category": "DINING", "amount": "30"}]
    say(app, paid, "split", shares=shares)

    def postings() -> list[tuple[Decimal, list[str], bool]]:
        named = {of["id"]: of["name"] for of in app.get("/tags").json()["items"]}
        return [
            (Decimal(of["amount"]), [named[tag] for tag in of["tags"][1]["tag_ids"]], of["tags"][1]["own"])
            for of in transaction(app, identity(app, "XK 4471"))["lines"]
            if of["posting"]
        ]

    second = [of["posting"] for of in transaction(app, paid)["lines"] if of["posting"]][1]
    say(app, paid, "tag", group_id=project, tag_ids=[home])
    assert postings() == [(60, ["家"], False), (30, ["家"], False)]  # without one of its own, the transaction's
    say(app, paid, "tag", group_id=project, tag_ids=[club], posting=second)
    assert postings() == [(60, ["家"], False), (30, ["会"], True)]
    assert filed(app, "XK 4471")["Projects"] == (["家", "会"], "person")
    assert by_label(app, project) == {"家": -60, "会": -30}

    undo(app, paid)
    assert postings() == [(60, ["家"], False), (30, ["家"], False)]
    say(app, paid, "tag", group_id=project, tag_ids=[], posting=second)
    read_again(app, read_files)
    paid = identity(app, "XK 4471")
    assert postings() == [(60, ["家"], False), (30, [], True)]
    say(app, paid, "tag", group_id=project, posting=second, reset=True)
    assert postings() == [(60, ["家"], False), (30, ["家"], False)]
    unknown = {"aspect": "tag", "group_id": project, "tag_ids": [home], "posting": "no such line"}
    assert app.post(f"/transactions/{paid}/words", json=unknown).status_code == 404
