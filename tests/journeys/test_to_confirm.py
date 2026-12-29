"""What is open after an upload, and what a person says back to it. The exports are invented; every figure is their
arithmetic."""

import time
from decimal import Decimal

import pytest
from household_books import booked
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
    rate = {"currency": "USD", "day": "2026-01-01", "rate": "2"}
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
