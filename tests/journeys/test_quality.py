"""What a person is told of how good the books are: why a sheet is off. The exports are invented; every figure is
their arithmetic."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_reports import DOLLARS, HOME, a_model_of_both_accounts

DAY = "2026-01-31"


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
    work(**model.settings)
    file_id = upload(app, "home.csv", HOME)
    upload(app, "dollars.csv", DOLLARS)  # no rate: in no total, and no cause of anything
    read_files(app)
    booked(app)
    assert report(app, "balance-sheet", as_of_date=DAY)["is_balanced"]
    assert causes(app) == (0, [])

    # No request can leave the books like this: a damaged store does. One line of each of two entries changes by
    # hand, and one of the dollars, which count on neither side.
    for memo, currency, more in (
        ("SERVICE CHARGE", "SGD", 5),
        ("Opening balance", "SGD", 2),
        ("SERVICE CHARGE", "USD", 7),
    ):
        sql(
            f"UPDATE journal_lines SET amount = amount + {more} WHERE position = 1 AND currency = '{currency}' "
            f"AND entry_id IN (SELECT id FROM journal_entries WHERE memo = '{memo}')"
        )

    sheet = report(app, "balance-sheet", as_of_date=DAY)
    assert (sheet["is_balanced"], Decimal(sheet["equation_delta"])) == (False, -3)
    # The charge took 5 more from the account than it spent, and the opening balance gave it 2 more than it opened.
    assert causes(app) == (-3, [("Opening balance", 2, ["home.csv"]), ("SERVICE CHARGE", -5, ["home.csv"])])
    # Before the day of the charge, only the opening balance is off.
    assert Decimal(report(app, "balance-sheet/causes", as_of_date="2026-01-15")["total"]) == 2

    # Reading the file again works the books out anew.
    assert app.post(f"/files/{file_id}/reading").status_code == 202
    read_files(app)
    booked(app)
    assert report(app, "balance-sheet", as_of_date=DAY)["is_balanced"]
    assert causes(app) == (0, [])
