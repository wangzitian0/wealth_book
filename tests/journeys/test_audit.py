"""What the audit page asks of the list beside its filters: which transactions stand under each group, and those that
are paired. The files are invented."""

import pytest
from household_books import booked
from test_category_tree import books_of_january
from test_to_confirm import DOLLARS


@pytest.mark.uc("UC-53")
def test_the_list_says_which_transactions_each_group_holds_and_which_are_paired(
    start, sign_in, work, model, read_files
):
    app = books_of_january(start, sign_in, work, model, read_files, **{"dollars.csv": DOLLARS})
    every = app.get("/transactions").json()["items"]
    of = {each["memo"]: each["id"] for each in every}
    said = {"aspect": "category", "category": "GROCERIES"}
    for memo in ("XK 4471", "QR 7F3K"):
        assert app.post(f"/transactions/{of[memo]}/words", json=said).status_code == 204
    booked(app)

    found = app.get("/transactions", params={"group_by": "category", "node": ["expense"]}).json()
    assert [(each["key"], each["count"], sorted(each["ids"])) for each in found["groups"]] == [
        ("GROCERIES", 2, sorted([of["XK 4471"], of["QR 7F3K"]])),
        ("TO_CONFIRM", 1, [of["ZB TRADING"]]),  # a side of the tree has what nobody has said the use of
    ]

    assert app.get("/transactions", params={"status": "paired"}).json()["items"] == []
    merged = app.post(f"/transactions/{of['XK 4471']}/words", json={"aspect": "merge", "other_id": of["QR 7F3K"]})
    assert merged.status_code == 204, merged.text
    booked(app)
    paired = app.get("/transactions", params={"status": "paired"}).json()
    assert ([each["id"] for each in paired["items"]], paired["total"]) == ([of["XK 4471"]], 1)
