"""The household's statements go in as PDF files and pictures, a worker reads them, and what they print comes back.

The stand-in model is shown pictures of pages. It tells the page from the marker that each one carries, and answers
with what that page prints (`common.testing.household_pdf`).
"""

import io
import time
from datetime import date, timedelta

import pypdfium2
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from test_csv import headers_of, rows_of, upload

from common.testing.household_ledger import PDF, load_ledger
from common.testing.household_pdf import document, read_marker, render

LEDGER = load_ledger()
# The statements of bank accounts and cards. A broker's statement lists holdings, which are not read yet.
STATEMENTS = {s.id: s for s in LEDGER.statements if s.format == PDF and not LEDGER.accounts[s.account].brokerage}
FILES = {name: render(document(LEDGER, statement)) for name, statement in STATEMENTS.items()}


def expected_rows(statement_id: str) -> list[tuple]:
    """The rows of one statement, from the arithmetic of the ledger."""
    statement = STATEMENTS[statement_id]
    account = LEDGER.accounts[statement.account]
    running = LEDGER.balance(account.key, statement.start - timedelta(days=1))
    rows = []
    for position, (row, text) in enumerate(LEDGER.listed(statement), start=1):
        running += row.amount
        way, after = "in" if row.amount > 0 else "out", None if account.card else f"{running:.4f}"
        rows.append((position, row.day.isoformat(), way, f"{abs(row.amount):.4f}", account.currency, text, after))
    return rows


def expected_header(statement_id: str) -> tuple:
    statement = STATEMENTS[statement_id]
    account = LEDGER.accounts[statement.account]
    ends = {"closing": statement.end, "opening": statement.start - timedelta(days=1)}
    balances = [
        (
            kind,
            f"{LEDGER.balance(account.key, day):.4f}",
            account.currency,
            (statement.end if kind == "closing" else statement.start).isoformat(),
        )
        for kind, day in ends.items()
    ]
    return account.number, balances


def checks_of(app) -> dict[str, list[tuple]]:
    names = {item["id"]: item["name"] for item in app.get("/files").json()["items"]}
    return {
        names[header["file_id"]]: [(check["currency"], check["difference"]) for check in header["checks"]]
        for header in app.get("/file-headers").json()["items"]
    }


def pages_shown(pictures) -> tuple[str, list[int]]:
    """The statement of the pictures, and the pages of it that are to be read."""
    markers = [read_marker(picture) for picture in pictures]
    index, numbers = markers[0][0], [page for _, page in markers]
    if numbers[0] == 1 and numbers[1:] and numbers[1] != 2:
        numbers = numbers[1:]  # page 1 is shown again for its headings
    return LEDGER.statements[index].id, numbers


def line(row, currency: str) -> dict:
    return {
        "date": row.day.isoformat(),
        "description": row.text,
        "amount": f"{abs(row.amount):.2f}",
        "direction": "IN" if row.amount > 0 else "OUT",
        "currency": currency,
        "balance_after": None if row.balance_after is None else f"{row.balance_after:.2f}",
    }


def reading_of(pictures) -> dict:
    """What a model that reads well answers: what the pages in the pictures print."""
    statement_id, numbers = pages_shown(pictures)
    statement = LEDGER.statements[read_marker(pictures[0])[0]]
    printed = document(LEDGER, statement)
    shown = [printed.pages[number - 1] for number in numbers]
    reply = {
        "account": printed.account_number,
        "card": printed.debt,
        "currency": printed.currency,
        "period_start": statement.start.isoformat(),
        "period_end": statement.end.isoformat(),
        "transactions": [line(row, printed.currency) for page in shown for row in page.rows],
    }
    for end in ("opening", "closing"):
        for page in shown:
            if (amount := getattr(page, end)) is not None:
                reply[f"{end}_balance"] = f"{amount:.2f}"
    return reply


def test_a_worker_reads_every_statement_of_the_household(start, sign_in, work, model, read_files):
    model.sees = reading_of
    app = sign_in(start())  # the server has no model: what is read, the worker reads
    for name, content in FILES.items():
        upload(app, f"{name}.pdf", content)

    # No worker runs: the files wait.
    time.sleep(2)
    assert {item["stage"] for item in app.get("/files").json()["items"]} == {"uploaded"}
    assert app.get("/source-rows").json() == {"items": []}
    assert model.pictures == []

    work(**model.settings)
    files = read_files(app, timeout=240)
    assert {name: (item["stage"], item["reason"]) for name, item in files.items()} == {
        f"{name}.pdf": ("read", None) for name in FILES
    }
    assert rows_of(app) == {f"{name}.pdf": expected_rows(name) for name in FILES}
    assert headers_of(app) == {f"{name}.pdf": expected_header(name) for name in FILES}
    assert checks_of(app) == {
        f"{name}.pdf": [(LEDGER.accounts[STATEMENTS[name].account].currency, "0.0000")] for name in FILES
    }
    # Every page of every file was shown, a few at a time.
    shown = [pages_shown(pictures) for pictures in model.pictures]
    assert max(len(numbers) for _, numbers in shown) <= 3
    for name, content in FILES.items():
        pages = len(pypdfium2.PdfDocument(content))
        assert sorted(number for found, numbers in shown if found == name for number in numbers) == [
            *range(1, pages + 1)
        ]


def careless_reading_of(pictures) -> dict:
    """What a model answers that makes the mistakes that the pages show to be mistakes. One row it loses for good."""
    reply = reading_of(pictures)
    statement_id, numbers = pages_shown(pictures)
    rows = reply["transactions"]
    turned = {"IN": "OUT", "OUT": "IN"}
    if statement_id == "dbs-current-2026-01":
        printed = document(LEDGER, STATEMENTS[statement_id])
        with_lines = []
        for page in (printed.pages[number - 1] for number in numbers):
            own = [line(row, printed.currency) for row in page.rows]
            if page.brought_forward is not None:  # the lines that only state a balance, as rows
                brought, carried = f"{page.brought_forward:.2f}", f"{page.carried_forward:.2f}"
                first = {"description": "Brought Forward", "amount": brought, "balance_after": brought}
                last = {"description": "Carried Forward", "amount": None, "balance_after": carried}
                own = [first, *own, last]
            with_lines += own
        for row in with_lines:
            if row["description"] == "UOB CARD PAYMENT":  # one direction against the running balance
                row["direction"] = "IN"
                break
        reply["transactions"] = with_lines
    elif statement_id == "uob-credit-card-2026-01":  # purchases printed without a sign, taken as money in
        for row in rows:
            row["direction"] = turned[row["direction"]]
    elif statement_id == "uob-credit-card-2026-02":  # not seen to be a card: what is owed looks like money held
        reply.update(card=False, currency=None)  # and its currency is said beside the rows only
    elif statement_id == "uob-credit-card-2026-03":  # "06 Mar" prints no year
        rows[0]["date"] = rows[0]["date"].replace("2026", "2024")
    elif statement_id == "citibank-usd-2026-01":  # JSON numbers with a sign, and no direction
        for row, printed_row in zip(rows, LEDGER.listed(STATEMENTS[statement_id]), strict=True):
            row.update(amount=float(printed_row[0].amount), direction=None, balance_after=float(row["balance_after"]))
        reply.update(opening_balance=float(reply["opening_balance"]), closing_balance=float(reply["closing_balance"]))
    elif statement_id == "ocbc-savings-2026-01":
        del rows[-1]
    return reply


def test_what_the_pages_show_to_be_wrong_is_put_right_and_what_is_lost_is_said(start, sign_in, work, model, read_files):
    model.sees = careless_reading_of
    app = sign_in(start())
    work(**model.settings)
    careless = [
        "dbs-current-2026-01",
        "uob-credit-card-2026-01",
        "uob-credit-card-2026-02",
        "uob-credit-card-2026-03",
        "citibank-usd-2026-01",
        "ocbc-savings-2026-01",
    ]
    for name in careless:
        upload(app, f"{name}.pdf", FILES[name])
    assert {item["stage"] for item in read_files(app, timeout=180).values()} == {"read"}

    lost = expected_rows("ocbc-savings-2026-01")[-1]
    expected = {f"{name}.pdf": expected_rows(name) for name in careless}
    expected["ocbc-savings-2026-01.pdf"] = expected_rows("ocbc-savings-2026-01")[:-1]
    assert rows_of(app) == expected
    assert headers_of(app) == {f"{name}.pdf": expected_header(name) for name in careless}
    gap = f"-{lost[3]}" if lost[2] == "out" else lost[3]
    assert checks_of(app) == {
        f"{name}.pdf": [(expected_rows(name)[0][4], gap if name == "ocbc-savings-2026-01" else "0.0000")]
        for name in careless
    }


def page_picture(name: str, page: int = 1) -> Image.Image:
    return pypdfium2.PdfDocument(FILES[name])[page - 1].render(scale=2).to_pil().convert("RGB")


def saved(image: Image.Image, format: str, **options) -> bytes:
    out = io.BytesIO()
    image.save(out, format, **options)
    return out.getvalue()


def scan_of(name: str) -> bytes:
    """A PDF that holds only a picture of the page, with the grain of paper on its empty lower half."""
    image = page_picture(name)
    grain = Image.effect_noise((image.width, image.height // 2), 40).convert("RGB")
    image.paste(grain, (0, image.height - grain.height))
    return saved(image, "PDF", resolution=144, quality=95)


def test_pictures_and_scans_are_read_like_pages(start, sign_in, work, model, read_files):
    two_currencies = {
        "account": "901-22-7",
        "period_start": "2026-04-01",
        "period_end": "2026-04-30",
        "balances": [
            {"currency": "SGD", "opening": "100.00", "closing": "80.00"},
            {"currency": "USD", "opening": "50.00", "closing": "75.00"},
        ],
        "transactions": [
            {"date": "2026-04-03", "description": "CORNER SHOP", "amount": "20.00", "direction": "OUT",
             "currency": "SGD"},
            {"date": "09/04/2026", "description": "CONVERSION", "reference": "REF 12", "amount": "25.00",
             "direction": "CR", "currency": "USD"},
        ],
    }  # fmt: skip
    marked = "dbs-savings-2026-01"  # its page of notices stands for a page that the ledger does not print

    def sees(pictures):
        statement_id, numbers = pages_shown(pictures)
        return two_currencies if statement_id == marked else reading_of(pictures)

    model.sees = sees
    app = sign_in(start())
    work(**model.settings)
    upload(app, "photo.png", saved(page_picture("citibank-usd-2026-01"), "PNG"))
    upload(app, "photo.jpg", saved(page_picture("ocbc-savings-2026-01"), "JPEG"))
    upload(app, "scan.pdf", scan_of("citibank-usd-2026-02"))
    upload(app, "text.pdf", FILES["citibank-usd-2026-03"])
    upload(app, "currencies.png", saved(page_picture(marked, page=3), "PNG"))
    assert {item["stage"] for item in read_files(app).values()} == {"read"}

    assert rows_of(app) == {
        "photo.png": expected_rows("citibank-usd-2026-01"),
        "photo.jpg": expected_rows("ocbc-savings-2026-01"),
        "scan.pdf": expected_rows("citibank-usd-2026-02"),
        "text.pdf": expected_rows("citibank-usd-2026-03"),
        "currencies.png": [
            (1, "2026-04-03", "out", "20.0000", "SGD", "CORNER SHOP", None),
            (2, "2026-04-09", "in", "25.0000", "USD", "CONVERSION REF 12", None),
        ],
    }
    start_day, end_day = date(2026, 4, 1).isoformat(), date(2026, 4, 30).isoformat()
    assert headers_of(app)["currencies.png"] == (
        "901-22-7",
        [
            ("closing", "80.0000", "SGD", end_day),
            ("closing", "75.0000", "USD", end_day),
            ("opening", "100.0000", "SGD", start_day),
            ("opening", "50.0000", "USD", start_day),
        ],
    )
    assert checks_of(app)["currencies.png"] == [("SGD", "0.0000"), ("USD", "0.0000")]
    # A scan is drawn larger than a page of text, and as a JPEG when it is too heavy as a PNG.
    drawn = {pages_shown(pictures)[0]: pictures[0] for pictures in model.pictures}
    scan, text = drawn["citibank-usd-2026-02"], drawn["citibank-usd-2026-03"]
    assert Image.open(io.BytesIO(scan)).width > Image.open(io.BytesIO(text)).width
    assert (Image.open(io.BytesIO(scan)).format, Image.open(io.BytesIO(text)).format) == ("JPEG", "PNG")


def made(pages: int = 1, **options) -> bytes:
    out = io.BytesIO()
    canvas = Canvas(out, **options)
    for number in range(pages):
        canvas.drawString(72, 700, f"page {number + 1}")
        canvas.showPage()
    canvas.save()
    return out.getvalue()


CANNOT_OPEN = "This file cannot be opened as a PDF. It may be damaged or locked with a password."
UNUSABLE = "The AI model gave an answer that cannot be used."
NOTHING = "No transaction and no balance was found in this file."


def test_a_statement_that_cannot_be_read_ends_with_a_reason(start, sign_in, work, model, read_files):
    notices = saved(page_picture("dbs-current-2026-01", page=4), "PNG")
    replies = {
        "dbs-current-2026-01": {"transactions": []},
        "dbs-current-2026-02": "I cannot tell.",
        # The reply ends early: a whole row inside it is not the statement.
        "dbs-current-2026-03": '{"transactions": [{"date": "2026-03-01", "amount": "1.00"},',
    }
    model.sees = lambda pictures: replies[pages_shown(pictures)[0]]
    unreadable = {
        "broken.pdf": (b"%PDF-1.7 invented", CANNOT_OPEN),
        "locked.pdf": (made(encrypt="invented password"), CANNOT_OPEN),
        "long.pdf": (made(31), "This PDF has 31 pages. At most 30 are read: split it and upload the parts."),
        "notices.png": (notices, NOTHING),
        "chatter.png": (saved(page_picture("dbs-current-2026-02", page=4), "PNG"), UNUSABLE),
        "cut.png": (saved(page_picture("dbs-current-2026-03", page=4), "PNG"), UNUSABLE),
    }
    app = sign_in(start())
    work(**model.settings)
    for name, (content, _) in unreadable.items():
        upload(app, name, content)

    files = read_files(app)
    assert {name: (item["stage"], item["reason"]) for name, item in files.items()} == {
        name: ("failed", reason) for name, (_, reason) in unreadable.items()
    }
    assert app.get("/source-rows").json() == {"items": []}
    assert app.get("/file-headers").json() == {"items": []}
    assert len(model.pictures) == len(replies)  # a PDF that is not opened is not sent anywhere
