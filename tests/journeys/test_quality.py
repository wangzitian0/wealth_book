"""What a person is told of how good the books are: why a sheet is off, a score of the data, and whether a report
package is ready. The exports are invented; every figure is their arithmetic."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_disclosures import frozen, status
from test_reports import DOLLARS, HOME, a_model_of_both_accounts
from test_to_confirm import FILES, a_model_of_these_files, open_points, upload_all

DAY = "2026-01-31"
QUARTER = {"start_date": "2026-01-01", "end_date": "2026-03-31"}


def quality(app, day: str = "2026-03-31") -> tuple:
    """The score, the grade, and the points and what is open of each part."""
    found = report(app, "quality", as_of_date=day)
    parts = {of["part"]: (of["points"], of["open"]) for of in found["parts"]}
    assert found["score"] == sum(points for points, _ in parts.values())
    assert sum(of["of"] for of in found["parts"]) == 100
    return found["score"], found["grade"], parts


def causes(app) -> tuple[Decimal, list[tuple]]:
    """The difference, and each entry that makes it: its memo, its part, and the files that it is from."""
    found = report(app, "balance-sheet/causes", as_of_date=DAY)
    items = [
        (of["memo"], Decimal(of["amount"]), [source["file_name"] for source in of["sources"]]) for of in found["items"]
    ]
    assert found["currency"] == "SGD"
    return Decimal(found["total"]), sorted(items)


@pytest.mark.uc("UC-43")
def test_a_sheet_that_is_off_names_the_entries_that_do_not_add_up(start, sign_in, work, model, read_files, sql):
    a_model_of_both_accounts(model)
    app = sign_in(start())
    worker = work(**model.settings)
    file_id = upload(app, "home.csv", HOME)
    upload(app, "dollars.csv", DOLLARS)  # no rate: in no total, and no cause of anything
    read_files(app)
    booked(app)
    assert report(app, "balance-sheet", as_of_date=DAY)["is_balanced"]
    assert causes(app) == (0, [])

    # A job that is still queued books anew, and would mend what is damaged below.
    work.stop(worker)
    # No request can leave the books like this: a damaged store does. One line of each of two entries changes by
    # hand, and one of the dollars, which count on neither side.
    for memo, currency, more in (
        ("SERVICE CHARGE", "SGD", 5),
        ("Opening balance", "SGD", 2),
        ("SERVICE CHARGE", "USD", 7),
    ):
        sql(
            f"UPDATE journal_lines SET amount = amount + {more} WHERE position = 1 AND currency = '{currency}' "
            f"AND version_id IN (SELECT id FROM transaction_versions WHERE memo = '{memo}')"
        )

    sheet = report(app, "balance-sheet", as_of_date=DAY)
    assert (sheet["is_balanced"], Decimal(sheet["equation_delta"])) == (False, -3)
    # The charge took 5 more from the account than it spent, and the opening balance gave it 2 more than it opened.
    assert causes(app) == (-3, [("Opening balance", 2, ["home.csv"]), ("SERVICE CHARGE", -5, ["home.csv"])])
    # Before the day of the charge, only the opening balance is off.
    assert Decimal(report(app, "balance-sheet/causes", as_of_date="2026-01-15")["total"]) == 2

    # Reading the file again works the books out anew.
    work(**model.settings)
    assert app.post(f"/files/{file_id}/reading").status_code == 202
    read_files(app)
    booked(app)
    assert report(app, "balance-sheet", as_of_date=DAY)["is_balanced"]
    assert causes(app) == (0, [])


@pytest.mark.uc("UC-41")
def test_the_data_has_a_score_and_a_package_says_whether_it_is_ready(start, sign_in, work, model, read_files, sql):
    a_model_of_these_files(model)
    app = sign_in(start())
    worker = work(**model.settings)
    empty = {"equation": (40, 0), "balances": (15, 0), "categories": (10, 0), "files": (5, 0)}
    assert quality(app) == (70, "C", empty)
    assert status(app, QUARTER) == ("draft", [], [])

    # February is in no file, March does not reach its balance, four of six payments say nothing, one file is broken.
    rate = {"currency": "USD", "day": "2026-01-01", "rate": "2"}
    assert app.put("/exchange-rates", json=rate).status_code == 204
    files = upload_all(app, read_files, FILES | {"broken.pdf": b"%PDF-1.4 and nothing more"})
    open_at_first = {"equation": (40, 0), "balances": (5, 2), "categories": (7, 4), "files": (5, 1)}
    assert quality(app) == (57, "D", open_at_first)
    said = {of["part"]: of["summary"] for of in report(app, "quality", as_of_date="2026-03-31")["parts"]}
    assert said["balances"] == "Figures of the files do not add up, in 2026-02, 2026-03."
    assert said["categories"] == "4 of 6 movements have no category."
    assert said["files"] == "1 of 4 files are not in the books."
    # Of the end of January: one of four payments has a category, and no money is unexplained yet.
    january = {"equation": (40, 0), "balances": (25, 0), "categories": (5, 3), "files": (5, 1)}
    assert quality(app, "2026-01-31") == (75, "C", january)

    # The score holds no report back.
    assert report(app, "balance-sheet", as_of_date=QUARTER["end_date"])["is_balanced"]
    assert Decimal(report(app, "income-statement", **QUARTER)["total_income"]) == 2000
    # What is open lowers the score and blocks no package.
    state, codes, points = status(app, QUARTER)
    assert (state, codes) == ("ready", [])
    assert {kind for kind, _ in points} == {"file", "difference", "payer"}

    # A person says what the payments were and takes the broken file away.
    unknown = {of["name"]: of["row_id"] for of in open_points(app) if of["kind"] == "payer"}
    answers = {"QR 7F3K": "DINING", "XK 4471": "SHOPPING", "ZB TRADING": "OFFICE"}
    words = [{"row_id": unknown[name], "category": category, "for_payer": True} for name, category in answers.items()]
    assert app.put("/judgements", json={"items": words}).status_code == 204
    assert app.delete(f"/files/{files['broken.pdf']['id']}").status_code == 204
    answered = {"equation": (40, 0), "balances": (5, 2), "categories": (20, 0), "files": (15, 0)}
    assert quality(app) == (80, "B", answered)

    # Without the export of March, nothing is unexplained.
    assert app.delete(f"/files/{files['march.csv']['id']}").status_code == 204
    clean = {"equation": (40, 0), "balances": (25, 0), "categories": (20, 0), "files": (15, 0)}
    assert quality(app) == (100, "A", clean)
    assert status(app, QUARTER) == ("ready", [], [])

    # Damaged books lose the points of the equation. The worker is stopped first: a job that it queued again when it
    # started, of a file that is deleted by now, would book anew and mend the damage.
    work.stop(worker)
    sql(
        "UPDATE journal_lines SET amount = amount + 1 WHERE position = 1 "
        "AND version_id IN (SELECT id FROM transaction_versions WHERE memo = 'QR 7F3K')"
    )
    assert quality(app) == (60, "C", clean | {"equation": (0, 1)})
    # Figures that contradict each other are what the readiness of a package holds against them: it is blocked. It can
    # still be frozen, and keeps that it was so.
    state, codes, _ = status(app, QUARTER)
    assert (state, codes) == ("blocked", ["balance_sheet_equation_failed", "cash_flow_bridge_failed"])
    assert frozen(app, QUARTER)["document"]["readiness"]["state"] == "blocked"
