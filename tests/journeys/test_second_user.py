"""Another user's data is not there."""

import uuid

import pytest


@pytest.mark.uc("UC-01")
def test_a_second_user_finds_nothing_of_the_first(start, sign_in):
    owner = sign_in(start(REGISTRATION_OPEN="true"))
    file_id = owner.post("/files", files={"file": ("statement.csv", b"date,amount\n")}).json()["id"]
    assert owner.patch("/settings", json={"base_currency": "USD"}).status_code == 200

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.get("/files").json() == {"items": []}
    assert other.get("/settings").json()["base_currency"] == "SGD"

    # Every route that takes an id. A new one fails here until it is checked too.
    by_id = {path for path in other.get("/openapi.json").json()["paths"] if "{" in path}
    only_changes = {"/files/{file_id}/reading", "/files/{file_id}/password"}
    assert by_id == {"/files/{file_id}", "/files/{file_id}/content"} | only_changes
    # What changes a file answers a stranger as it answers for a file that nobody has.
    for method, path, body in (
        ("DELETE", "/files/{file_id}", None),
        ("POST", "/files/{file_id}/reading", None),
        ("POST", "/files/{file_id}/password", {"password": "not theirs"}),
    ):
        theirs = other.request(method, path.format(file_id=file_id), json=body)
        nobodys = other.request(method, path.format(file_id=uuid.uuid4()), json=body)
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), (method, path)
        assert theirs.json()["detail"] == nobodys.json()["detail"]
    for path in by_id - only_changes:
        assert owner.get(path.format(file_id=file_id)).status_code == 200
        theirs = other.get(path.format(file_id=file_id))
        nobodys = other.get(path.format(file_id=uuid.uuid4()))
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), path
        assert theirs.json()["detail"] == nobodys.json()["detail"]

    # The same bytes are one file per user, not one in the whole app.
    assert other.post("/files", files={"file": ("statement.csv", b"date,amount\n")}).status_code == 201
