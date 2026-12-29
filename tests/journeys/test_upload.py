"""A statement of the invented household goes in, is listed, and comes back byte for byte."""

import uuid
from datetime import datetime

import pytest

from common.testing.household_ledger import PDF, load_ledger, render_statement
from common.testing.household_pdf import document, render

TEN_MB = 10_485_760


@pytest.fixture(scope="module")
def statements() -> dict[str, bytes]:
    """One PDF and one CSV statement, as `make statements` renders them."""
    ledger = load_ledger()
    pdf = next(statement for statement in ledger.statements if statement.format == PDF)
    csv = next(statement for statement in ledger.statements if statement.format != PDF)
    return {pdf.filename: render(document(ledger, pdf)), csv.filename: render_statement(ledger, csv)}


def upload(app, name, content):
    return app.post("/files", files={"file": (name, content)})


def test_an_upload_is_listed_and_comes_back_as_it_was_sent(start, sign_in, statements):
    app = sign_in(start())
    assert app.get("/files").json() == {"items": []}

    added = {}
    for name, content in statements.items():
        response = upload(app, name, content)
        assert response.status_code == 201, response.text
        added[name] = response.json()["id"]

    listed = app.get("/files").json()["items"]
    assert [(item["id"], item["name"], item["stage"]) for item in listed] == [
        (added[name], name, "uploaded") for name in reversed(statements)
    ]
    for item in listed:
        assert datetime.fromisoformat(item["stage_at"]).utcoffset() is not None
        assert app.get(f"/files/{item['id']}").json() == item

    types = {".pdf": "application/pdf", ".csv": "text/csv"}
    for name, content in statements.items():
        back = app.get(f"/files/{added[name]}/content")
        assert back.content == content
        assert back.headers["content-type"] == types[name[-4:]]
        assert back.headers["x-content-type-options"] == "nosniff"

    assert app.get("/files", params={"limit": 1}).json()["items"] == listed[:1]
    assert app.get("/files", params={"offset": 1}).json()["items"] == listed[1:]
    assert app.get("/files", params={"limit": 501}).status_code == 422
    assert app.get(f"/files/{uuid.uuid4()}").status_code == 404


@pytest.mark.uc("UC-09")
def test_the_same_bytes_twice_are_a_conflict(start, sign_in, statements):
    app = sign_in(start())
    name, content = next(iter(statements.items()))
    assert upload(app, name, content).status_code == 201
    for again in (name, "another-name.pdf"):
        refused = upload(app, again, content)
        assert (refused.status_code, refused.json()["error_id"]) == (409, "conflict")
    assert [item["name"] for item in app.get("/files").json()["items"]] == [name]


@pytest.mark.parametrize("chunked", [False, True], ids=["content-length", "chunked"])
def test_a_body_over_the_bound_is_refused_before_the_login_check(start, chunked):
    app = start()
    head = b'--edge\r\nContent-Disposition: form-data; name="file"; filename="large.pdf"\r\n\r\n'
    parts = [head, *[b"x" * 1024 * 1024] * 11, b"\r\n--edge--\r\n"]
    refused = app.post(
        "/files",
        content=iter(parts) if chunked else b"".join(parts),  # an iterator is sent without Content-Length
        headers={"Content-Type": "multipart/form-data; boundary=edge"},
    )
    assert ("content-length" in refused.request.headers) is not chunked
    assert refused.status_code == 413, refused.text
    if chunked:  # a declared length over the bound is refused in plain text by the framework, before the app
        assert refused.json()["error_id"] == "content_too_large"
        assert refused.json()["request_id"] == refused.headers["x-request-id"]
    # A body within the bound gets as far as the login check.
    assert upload(app, "full.pdf", b"x" * TEN_MB).status_code == 401


def test_the_type_and_the_size_are_bounded(start, sign_in):
    app = sign_in(start())
    for name in ("notes.txt", "statement", "statement.pdf.exe"):
        refused = upload(app, name, b"text")
        assert (refused.status_code, refused.json()["error_id"]) == (422, "unprocessable_entity"), name
    too_large = upload(app, "large.pdf", b"x" * (TEN_MB + 1))
    assert (too_large.status_code, too_large.json()["error_id"]) == (413, "content_too_large")
    assert app.get("/files").json() == {"items": []}

    for name in ("full.PDF", "photo.png", "photo.jpg", "scan.jpeg"):
        content = name.encode().ljust(TEN_MB if name == "full.PDF" else 100, b"x")
        assert upload(app, name, content).status_code == 201, name
    assert len(app.get("/files").json()["items"]) == 4
