"""What a package says about itself: its notes, what is open and whether it is ready. The files are those of
`test_to_confirm` and a broker list of `test_holdings`; every figure is their arithmetic."""

import io
import json
import zipfile
from decimal import Decimal

import pytest
from test_holdings import EXPORT, MARCH_FIRST
from test_holdings import state as state_a_price
from test_to_confirm import FILES, a_model_of_these_files, upload_all

QUARTER = {"start_date": "2026-01-01", "end_date": "2026-03-31"}
JANUARY = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
NOTES = [
    "basis-of-preparation",
    "reporting-period-and-currency",
    "valuation-basis",
    "investment-market-data",
    "source-confidence-review",
    "restricted-asset-treatment",
    "statement-disposition-policy",
]


def status(app, period: dict) -> tuple:
    """The state of a package of a period, what blocks it, and what is open."""
    found = app.get("/reports/packages/status", params=period)
    assert found.status_code == 200, found.text
    readiness = found.json()["readiness"]
    codes = [of["code"] for of in readiness["blockers"]]
    return readiness["state"], codes, [(of["kind"], of["says"]) for of in found.json()["open_points"]]


def frozen(app, period: dict) -> dict:
    """A package of a period: it is made whatever is open and whatever its state."""
    made = app.post("/reports/packages", json=period)
    assert made.status_code == 201, made.text
    return made.json()


@pytest.mark.uc("UC-46")
def test_a_package_says_what_is_open_and_whether_it_is_ready_and_is_frozen_all_the_same(
    start, sign_in, work, model, read_files
):
    a_model_of_these_files(model)
    model.says("Holdings of", EXPORT)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    assert status(app, QUARTER) == ("draft", [], [])
    assert frozen(app, QUARTER)["document"]["readiness"] == {"state": "draft", "blockers": []}

    files = upload_all(app, read_files, FILES | {"broken.pdf": b"%PDF-1.4 and nothing more", "broker.csv": MARCH_FIRST})
    # No rate for the dollars: their money is in no total, which is said, and the package is made with it so.
    state, codes, _ = status(app, QUARTER)
    assert (state, codes) == ("blocked", ["missing_fx_rates"])
    package = frozen(app, QUARTER)
    assert package["document"]["readiness"]["blockers"] == [
        {
            "code": "missing_fx_rates",
            "label": "An exchange rate is missing",
            "reason": "No exchange rate for USD/SGD: those amounts are in no total.",
        }
    ]
    exported = app.get(f"/reports/packages/{package['id']}/export", params={"format": "zip"})
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(exported.content)).read("manifest.json"))
    assert (manifest["readiness"], manifest["blockers"]) == ("blocked", package["document"]["readiness"]["blockers"])

    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2026-01-01", "rate": "2"}).status_code == 204
    unreadable = ("file", f"broken.pdf could not be read: {files['broken.pdf']['reason']}")
    unvalued = ("holding", "QZW has no value: it is in no total.")
    state, codes, points = status(app, QUARTER)
    assert (state, codes) == ("ready", [])
    assert points == [
        unreadable,
        ("difference", "SGD 370.00 between the balances of 2333 is in no row."),
        ("payer", "Nobody knows what USD 60.00 paid to ZB TRADING was for."),
        ("payer", "Nobody knows what SGD 115.00 paid to XK 4471 was for."),
        ("payer", "Nobody knows what SGD 40.00 paid to QR 7F3K was for."),
        ("difference", "SGD 10.00 between the balances of 2333 is in no row."),
        unvalued,
    ]
    # A period that ends earlier has only what was open by then; the list of the broker is of a later day.
    assert status(app, JANUARY)[2] == [
        unreadable,
        ("payer", "Nobody knows what USD 60.00 paid to ZB TRADING was for."),
        ("payer", "Nobody knows what SGD 90.00 paid to XK 4471 was for."),
        ("payer", "Nobody knows what SGD 40.00 paid to QR 7F3K was for."),
    ]

    # What a package would hold can be read before it is frozen, and reading it keeps nothing.
    kept = app.get("/reports/packages").json()
    seen = app.get("/reports/packages/preview", params=QUARTER)
    assert seen.status_code == 200, seen.text
    assert app.get("/reports/packages").json() == kept
    package = frozen(app, QUARTER)
    document = package["document"]
    assert seen.json() == document
    assert [(of["kind"], of["says"]) for of in document["open_points"]] == points
    assert [(of["amount"], of["currency"]) for of in document["open_points"][1:3]] == [
        ("370.0000", "SGD"),
        ("60.0000", "USD"),
    ]
    notes = {of["note_id"]: of["disclosure"] for of in document["notes"]["items"]}
    assert list(notes) == NOTES
    assert "not a regulated filing" in document["notes"]["non_compliance_statement"]
    assert "under the US-like standard" in notes["basis-of-preparation"]
    assert "of 2026-01-01 to 2026-03-31" in notes["reporting-period-and-currency"]
    assert "Amounts are in SGD." in notes["reporting-period-and-currency"]
    assert notes["restricted-asset-treatment"] == "Nothing on the balance sheet of this date is restricted or illiquid."

    # An account of which nobody has said the kind is open too, once money is on it.
    body = {"name": "Flat deposit", "type": "asset", "currency": "SGD"}
    made = app.post("/accounts", json=body)
    assert made.status_code == 201, made.text
    body = {"day": "2026-03-01", "balances": {made.json()["id"]: "800"}}
    assert app.put("/accounts/opening-balances", json=body).status_code == 204
    unsorted = ("account", "Nobody has said what kind of account Flat deposit is.")
    assert status(app, QUARTER)[2] == [*points[:-1], unsorted, unvalued]

    # A package leaves what is restricted off its balance sheet, and its note names what was left out. One that is asked
    # to include it says how much of the sheet it is. The first package keeps what it said when the books go on.
    body = {"name": "Unvested grant", "kind": "rsu", "day": "2026-03-01", "currency": "SGD", "value": "900"}
    assert app.put("/valuations", json=body).status_code == 204
    without = frozen(app, QUARTER)["document"]
    within = frozen(app, QUARTER | {"include_restricted": True})["document"]
    named = [{of["name"] for of in each["balance_sheet"]["assets"]} for each in (without, within)]
    assert named[1] - named[0] == {"Unvested grant (restricted stock units)"}
    totals = [Decimal(each["balance_sheet"]["total_assets"]) for each in (without, within)]
    assert totals[1] - totals[0] == 900 and without["balance_sheet"]["is_balanced"]
    assert without["notes"]["items"][5]["disclosure"].startswith(
        "This package leaves out of the balance sheet what is restricted or illiquid, and what is owed on it: "
        "Unvested grant (restricted stock units) SGD 900.00. Net worth with them is SGD "
    )
    later = within["notes"]["items"][5]["disclosure"]
    assert later.startswith("The balance sheet includes SGD 900.00 of restricted or illiquid holdings.")
    assert app.get(f"/reports/packages/{package['id']}").json() == package

    # A price of a later day values the security for the screen, which asks for today, and not for a quarter before it.
    state_a_price(app, "2.00", "QZW", "2026-04-01")
    assert status(app, QUARTER)[2] == [*points[:-1], unsorted, unvalued]
    assert "holding" not in {of["kind"] for of in app.get("/to-confirm").json()["items"]}

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert status(other, QUARTER) == ("draft", [], [])
