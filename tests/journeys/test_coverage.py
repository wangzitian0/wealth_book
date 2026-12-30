"""What the files cover of each account. The exports are invented."""

from datetime import date
from decimal import Decimal

import pytest
from household_books import booked
from test_csv import upload
from test_to_confirm import FILES, a_model_of_these_files, export, upload_all


def covered(app, on: str) -> dict[str, dict]:
    found = app.get("/accounts/coverage", params={"as_of_date": on})
    assert found.status_code == 200, found.text
    return {of["name"]: of for of in found.json()["items"]}


def spans(of: dict, kind: str) -> list[tuple[str, str]]:
    return [(span["start"], span["end"]) for span in of[kind]]


def month(number: str, name: str, start: str, end: str, opening: str, closing: str, *rows: str) -> bytes:
    return export(name, number, start, end, opening, closing, *rows)


# Of one account: January, February from the day that January ends on, the middle of February once more, and May. No
# money moved between February and May. Of another one: January and April, with other balances in between.
SAVED = {
    "january.csv": month(
        "111-222-333", "Everyday account of", "2026-01-01", "2026-01-31", "100.00", "60.00",
        "2026-01-09,QR 7F3K,-40.00",
    ),
    "february.csv": month(
        "111-222-333", "Everyday account of", "2026-01-31", "2026-02-28", "60.00", "35.00",
        "2026-02-12,XK 4471,-25.00",
    ),
    "middle.csv": month(
        "111-222-333", "Everyday account of", "2026-02-10", "2026-02-20", "60.00", "35.00",
        "2026-02-12,XK 4471,-25.00",
    ),
    "may.csv": month(
        "111-222-333", "Everyday account of", "2026-05-01", "2026-05-31", "35.00", "25.00",
        "2026-05-04,QR 7F3K,-10.00",
    ),
}  # fmt: skip


@pytest.mark.uc("UC-06")
def test_many_months_uploaded_at_once_show_which_are_held_and_where_the_gaps_are(
    start, sign_in, work, model, read_files
):
    a_model_of_these_files(model)
    work(**model.settings)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    assert covered(app, "2026-04-01") == {}
    upload_all(app, read_files, {name: FILES[name] for name in ("january.csv", "march.csv")})

    of = covered(app, "2026-05-15")["2333"]
    assert (of["currency"], of["months"], of["missing"]) == ("SGD", ["2026-01", "2026-03"], ["2026-02"])
    assert (spans(of, "gaps"), spans(of, "overlaps")) == ([("2026-02-01", "2026-02-28")], [])
    assert (of["latest"], of["days_old"], of["stale"]) == ("2026-03-31", 45, False)
    assert Decimal(of["balance"]) == 2485  # what the latest file prints, not what its rows reach
    of = covered(app, "2026-05-16")["2333"]
    assert (of["days_old"], of["stale"]) == (46, True)

    for listed in app.get("/files").json()["items"]:
        assert app.delete(f"/files/{listed['id']}").status_code == 204
    assert covered(app, "2026-06-01") == {}

    upload_all(app, read_files, SAVED)
    of = covered(app, "2026-06-01")["2333"]
    # The days between February and May are no gap: nothing moved in them. The day that January and February share is
    # no overlap; the days that the file of the middle of February shows again are.
    assert (of["months"], of["missing"]) == ([f"2026-{number:02d}" for number in range(1, 6)], [])
    assert spans(of, "gaps") == []
    assert spans(of, "overlaps") == [("2026-02-10", "2026-02-20")]
    assert (of["latest"], of["days_old"], of["stale"]) == ("2026-05-31", 1, False)
    assert Decimal(of["balance"]) == 25

    # Each account by itself, and nothing of another user's.
    dollars = month(
        "444-555-666", "Dollar account of", "2025-12-01", "2025-12-31", "600.00", "560.00",
        "2025-12-15,ZB TRADING,-40.00",
    )  # fmt: skip
    upload(app, "dollars.csv", dollars)
    booked(app)
    found = covered(app, "2026-06-01")
    assert set(found) == {"2333", "5666"}
    assert (found["5666"]["months"], found["5666"]["stale"]) == (["2025-12"], True)
    today = (date.today() - date(2026, 5, 31)).days
    assert app.get("/accounts/coverage").json()["items"][0]["days_old"] == today
    stranger = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert covered(stranger, "2026-06-01") == {}
