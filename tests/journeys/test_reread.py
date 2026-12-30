"""A statement whose reading does not add up is read again: what the printed balances show to be wrong is looked at
once more, and a reading is replaced only by another one of the file that checks better.

The stand-in model can tell a second look at a page from the first: its picture is larger.
"""

import io

from PIL import Image
from test_csv import headers_of, rows_of, upload
from test_statements import FILES, checks_of, expected_header, expected_rows, reading_of

from common.testing.household_pdf import read_marker

CURRENT = "dbs-current-2026-02"  # five pages with a running balance: two calls read them
SAVINGS = "ocbc-savings-2026-01"
CARD = "uob-credit-card-2026-01"  # no running balance: only the two ends say that a row is missing
TOLD = "Check results of your previous answer"


def markers_of(pictures: list[bytes]) -> list[tuple[int, int]]:
    markers = [read_marker(picture) for picture in pictures]
    if len(markers) > 1 and markers[0][1] == 1 and markers[1][1] != 2:  # page 1 again, for its headings
        markers = markers[1:]
    return markers


def closer(pictures: list[bytes]) -> bool:
    return Image.open(io.BytesIO(pictures[-1])).width > 1200


def without(reply: dict, text: str) -> dict:
    entry = reply["accounts"][0]
    entry["transactions"] = [row for row in entry["transactions"] if row["description"] != text]
    return reply


def told(model) -> list[str]:
    return [prompt for prompt in model.prompts if TOLD in prompt]


def test_a_row_that_the_first_reading_drops_or_misreads_is_read_again(start, sign_in, work, model, read_files):
    lost = {name: expected_rows(name)[-2][5] for name in (SAVINGS, CARD)}
    misread = expected_rows(CURRENT)[5]

    def sees(pictures):
        markers = markers_of(pictures)
        reply = reading_of(markers)
        if closer(pictures):
            return reply
        name = next(of for of in (CURRENT, SAVINGS, CARD) if expected_header(of)[1] == reply["institution"])
        if name != CURRENT:
            return without(reply, lost[name])
        for row in reply["accounts"][0]["transactions"]:
            if row["description"] == misread[5] and row["date"] == misread[1]:
                row["amount"] = f"{float(row['amount']) + 9:.2f}"
        return reply

    model.sees = sees
    app = sign_in(start())
    work(**model.settings)
    for name in (CURRENT, SAVINGS, CARD):
        upload(app, f"{name}.pdf", FILES[name])
    assert {item["stage"] for item in read_files(app, timeout=180).values()} == {"read"}

    assert rows_of(app) == {f"{name}.pdf": expected_rows(name) for name in (CURRENT, SAVINGS, CARD)}
    assert headers_of(app) == {f"{name}.pdf": [expected_header(name)] for name in (CURRENT, SAVINGS, CARD)}
    assert checks_of(app) == {f"{name}.pdf": [("SGD", "0.0000")] for name in (CURRENT, SAVINGS, CARD)}
    # The model was told what was wrong, and only the pages that it is about were shown again, larger.
    again = [markers_of(pictures) for pictures in model.pictures if closer(pictures)]
    assert sorted(len(markers) for markers in again) == [1, 1, 3]
    assert len(told(model)) == 3
    assert any("printed balance" in prompt for prompt in told(model))
    assert any("closing balance" in prompt for prompt in told(model))


def test_a_balance_that_one_reading_misses_or_misreads_comes_from_another(start, sign_in, work, model, read_files):
    savings_lost = expected_rows(SAVINGS)[-1][5]

    def sees(pictures):
        reply = reading_of(markers_of(pictures))
        entry = reply["accounts"][0]
        if "HEADER AND BALANCES ONLY" in model.prompts[-1] or closer(pictures):
            return reply
        if entry["currency"] == "USD":  # one digit of the closing balance
            entry["closing_balance"] = f"{float(entry['closing_balance']) + 100:.2f}"
            return reply
        del entry["opening_balance"], entry["closing_balance"]  # nothing says that a row is missing
        return without(reply, savings_lost)

    model.sees = sees
    app = sign_in(start())
    work(**model.settings)
    upload(app, "usd.pdf", FILES["citibank-usd-2026-01"])
    read_files(app)
    assert rows_of(app)["usd.pdf"] == expected_rows("citibank-usd-2026-01")
    assert headers_of(app)["usd.pdf"] == [expected_header("citibank-usd-2026-01")]
    assert len(model.pictures) == 2  # the rows were right: no page is read again

    upload(app, "savings.pdf", FILES[SAVINGS])
    read_files(app)
    assert rows_of(app)["savings.pdf"] == expected_rows(SAVINGS)
    assert headers_of(app)["savings.pdf"] == [expected_header(SAVINGS)]
    assert checks_of(app) == {"usd.pdf": [("USD", "0.0000")], "savings.pdf": [("SGD", "0.0000")]}


def test_what_no_reading_adds_up_is_shown_as_it_was_first_read(start, sign_in, work, model, read_files):
    first, second = expected_rows(SAVINGS)[-1], expected_rows(SAVINGS)[-2]

    def sees(pictures):
        reply = reading_of(markers_of(pictures))
        if reply["institution"] == expected_header(CARD)[1]:
            # The second look gives no usable answer.
            return "I cannot tell." if closer(pictures) else without(reply, expected_rows(CARD)[0][5])
        reply = without(reply, first[5])
        return without(reply, second[5]) if closer(pictures) else reply  # the second look is worse

    model.sees = sees
    app = sign_in(start())
    work(**model.settings)
    upload(app, "savings.pdf", FILES[SAVINGS])
    upload(app, "card.pdf", FILES[CARD])
    files = read_files(app, timeout=180)
    assert {name: (item["stage"], item["reason"]) for name, item in files.items()} == {
        "savings.pdf": ("read", None),
        "card.pdf": ("read", None),
    }
    assert rows_of(app)["savings.pdf"] == expected_rows(SAVINGS)[:-1]
    assert [row[1:] for row in rows_of(app)["card.pdf"]] == [row[1:] for row in expected_rows(CARD)[1:]]
    checks = checks_of(app)
    assert checks["savings.pdf"] == [("SGD", f"-{first[3]}" if first[2] == "out" else first[3])]
    assert checks["card.pdf"][0][1] != "0.0000"
    # Each file is one call: the file, its balances apart, and its page again. The same question is not asked twice.
    assert len(model.pictures) == 3 + 3
