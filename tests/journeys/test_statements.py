"""The household's statements go in as PDF files and pictures, a worker reads them, and what they print comes back.
The bank and card statements of the household are then in its books (`household_books`).

The stand-in model is shown pictures of pages. It tells the page from the marker that each one carries, and answers
with what that page prints (`common.testing.household_pdf`).
"""

import io
import time
from datetime import date, timedelta
from itertools import groupby

import household_books as books
import pypdfium2
import pytest
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from test_csv import headers_of, rows_by_account, rows_of, upload

from common.testing.household_ledger import PDF, load_ledger
from common.testing.household_pdf import document, read_marker, render

LEDGER = load_ledger()
# The statements of bank accounts and cards list rows; those of the broker list holdings.
STATEMENTS = {s.id: s for s in LEDGER.statements if s.format == PDF}
FILES = {name: render(document(LEDGER, statement)) for name, statement in STATEMENTS.items()}


def expected_rows(statement_id: str) -> list[tuple]:
    """The rows of one statement, from the arithmetic of the ledger."""
    statement = STATEMENTS[statement_id]
    account = LEDGER.accounts[statement.account]
    running = LEDGER.balance(account.key, statement.start - timedelta(days=1))
    rows = []
    for position, (row, text) in enumerate(LEDGER.listed(statement), start=1):
        running += row.amount
        way = "in" if row.amount > 0 else "out"
        after = None if account.card or statement.interest_by_day else f"{running:.4f}"
        rows.append((position, row.day.isoformat(), way, f"{abs(row.amount):.4f}", account.currency, text, after))
    return rows


def expected_holdings(app) -> dict[str, tuple]:
    """The list of holdings that each file of the broker prints: its day, and each line."""
    return {
        f"{name}.pdf": (
            statement.end.isoformat(),
            [
                (of.symbol, f"{of.quantity:.8f}", f"{of.price:.8f}", f"{of.market_value:.4f}", f"{of.cost_basis:.4f}")
                for of in statement.positions
            ],
        )
        for name, statement in STATEMENTS.items()
        if statement.positions
    }


def holdings_of(app) -> dict[str, tuple]:
    names = {item["id"]: item["name"] for item in app.get("/files").json()["items"]}
    fields = ("symbol", "units", "price", "value", "cost")
    return {
        names[header["file_id"]]: (
            header["listed"]["on"],
            [tuple(of[field] for field in fields) for of in header["listed"]["holdings"]],
        )
        for header in app.get("/file-headers").json()["items"]
        if header["listed"] is not None
    }


def expected_header(statement_id: str) -> tuple:
    statement = STATEMENTS[statement_id]
    account = LEDGER.accounts[statement.account]
    if account.brokerage:  # it prints what is held, and a model that reads well takes the total for no balance
        return last_four(account.number), account.institution, account.card, []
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
    return last_four(account.number), account.institution, account.card, balances


def last_four(number: str) -> str:
    return number.replace("-", "")[-4:]


def checks_of(app) -> dict[str, list[tuple]]:
    names = {item["id"]: item["name"] for item in app.get("/files").json()["items"]}
    found: dict[str, list[tuple]] = {}
    for header in app.get("/file-headers").json()["items"]:
        checks = [(check["currency"], check["difference"]) for check in header["checks"]]
        found.setdefault(names[header["file_id"]], []).extend(checks)
    return found


def assert_no_whole_number_is_kept(app) -> None:
    kept = app.get("/source-rows").text + app.get("/file-headers").text
    for account in LEDGER.accounts.values():
        assert not account.number or account.number not in kept


def reader(answer):
    """A model that looks at the markers of the pages it is to read, and answers `answer(markers)`."""
    first_pictures = set()

    def sees(pictures):
        if len(pictures) > 1 and pictures[0] in first_pictures:  # page 1 is shown again for its headings
            pictures = pictures[1:]
        first_pictures.add(pictures[0])
        return answer([read_marker(picture) for picture in pictures])

    return sees


def statement_of(markers) -> str:
    return LEDGER.statements[markers[0][0]].id


def line(row, currency: str) -> dict:
    return {
        "date": row.day.isoformat(),
        "description": row.text,
        "amount": f"{abs(row.amount):.2f}",
        "direction": "IN" if row.amount > 0 else "OUT",
        "currency": currency,
        "balance_after": None if row.balance_after is None else f"{row.balance_after:.2f}",
    }


def reading_of(markers) -> dict:
    """What a model that reads well answers: what the pages print, each account number copied as printed."""
    accounts = []
    for index, shown in groupby(markers, key=lambda marker: marker[0]):
        statement = LEDGER.statements[index]
        printed = document(LEDGER, statement)
        pages = [printed.pages[number - 1] for _, number in shown]
        entry = {
            "account_number": printed.account_number,
            "card": printed.debt,
            "currency": printed.currency,
            "transactions": [line(row, printed.currency) for page in pages for row in page.rows],
        }
        if statement.positions:  # the total of the holdings is no balance, and a model that reads well leaves it out
            entry["holdings"] = [
                {
                    "symbol": of.symbol,
                    "units": f"{of.quantity}",
                    "price": f"{of.price:.2f}",
                    "value": f"{of.market_value:.2f}",
                    "cost": f"{of.cost_basis:.2f}",
                    "currency": printed.currency,
                }
                for page in pages
                for of in page.positions
            ]
            entry["holdings_date"] = statement.end.isoformat()
            accounts.append(entry)
            continue
        for end in ("opening", "closing"):
            for page in pages:
                if (amount := getattr(page, end)) is not None:
                    entry[f"{end}_balance"] = f"{amount:.2f}"
        accounts.append(entry)
    first = LEDGER.statements[markers[0][0]]
    return {
        "institution": LEDGER.accounts[first.account].institution,
        "period_start": first.start.isoformat(),
        "period_end": first.end.isoformat(),
        "accounts": accounts,
    }


@pytest.mark.uc(
    "UC-05", "UC-06", "UC-07", "UC-13", "UC-14", "UC-15", "UC-19", "UC-27", "UC-28", "UC-32", "UC-42", "UC-44"
)
def test_every_statement_of_the_household_is_read_and_booked(start, sign_in, work, model, read_files, rates):
    shown: list[list[tuple[int, int]]] = []
    model.sees = reader(lambda markers: shown.append(markers) or reading_of(markers))
    books.a_model_of_the_books(model)
    # The server has no model: what is read, the worker reads. The rate provider knows no rate yet.
    app = sign_in(start(REGISTRATION_OPEN="true", **rates.settings))
    for name, content in FILES.items():
        upload(app, f"{name}.pdf", content)

    # No worker runs: the files wait.
    time.sleep(2)
    assert {item["stage"] for item in app.get("/files").json()["items"]} == {"uploaded"}
    assert app.get("/source-rows").json() == {"items": []}
    assert model.pictures == []

    work(**model.settings, **rates.settings)
    files = read_files(app)
    assert {name: (item["stage"], item["reason"]) for name, item in files.items()} == {
        f"{name}.pdf": ("read", None) for name in FILES
    }
    assert rows_of(app) == {f"{name}.pdf": expected_rows(name) for name in FILES if expected_rows(name)}
    assert headers_of(app) == {f"{name}.pdf": [expected_header(name)] for name in FILES}
    assert holdings_of(app) == expected_holdings(app)
    assert_no_whole_number_is_kept(app)
    assert checks_of(app) == {
        f"{name}.pdf": [(LEDGER.accounts[STATEMENTS[name].account].currency, "0.0000")] if expected_rows(name) else []
        for name in FILES
    }
    # Every page of every file was shown, a few at a time.
    assert max(len(markers) for markers in shown) <= 3
    for name, content in FILES.items():
        pages = len(pypdfium2.PdfDocument(content))
        read = sorted(number for markers in shown if statement_of(markers) == name for _, number in markers)
        assert read == [*range(1, pages + 1)]

    # Without a rate for the dollar all is booked and balances in its own currency.
    books.booked(app)
    entries = books.entries_of(app)
    books.assert_balanced(entries, "amount")
    assert {line["base_amount"] for entry in entries for line in entry["lines"] if line["currency"] == "USD"} == {None}
    books.put_rates(app)

    # Another user uploads everything in the opposite order, while the owner's CSV exports arrive later.
    # This one states no rate: the provider has it by now, and it is fetched.
    rates.closes["USDSGD"] = str(LEDGER.rates["USD"])
    other = sign_in(start(REGISTRATION_OPEN="true", **rates.settings), "other@example.com")
    model.sees = reader(reading_of)
    everything = {f"{name}.pdf": content for name, content in FILES.items()} | books.CSV_FILES
    for name in reversed(everything):
        upload(other, name, everything[name])
    for name, content in books.CSV_FILES.items():
        upload(app, name, content)
    # One worker takes the files in the order in which they came, and the other user's came first. Waiting for those
    # first, each wait is for files that the worker is reading.
    read_files(other)
    read_files(app)
    books.booked(app)
    books.assert_the_books(app)
    books.assert_the_reports(app)

    books.booked(other)
    assert books.books_without_ids(other) == books.books_without_ids(app)
    books.assert_the_reports(other)
    assert "USDSGD" in rates.asked
    books.assert_nobody_else_can_say_a_word(other, app)
    books.assert_a_word_is_kept_and_taken_back(app)
    books.assert_what_no_file_explains_is_to_confirm(app, read_files)
    books.assert_a_card_statement_replaces_its_bill(app, read_files)


def careless_reading_of(markers) -> dict:
    """What a model answers that makes the mistakes that the pages show to be mistakes. One row it loses for good."""
    reply = reading_of(markers)
    statement_id = statement_of(markers)
    entry = reply["accounts"][0]
    rows = entry["transactions"]
    turned = {"IN": "OUT", "OUT": "IN"}
    if statement_id == "dbs-current-2026-01":
        printed = document(LEDGER, STATEMENTS[statement_id])
        with_lines = []
        for page in (printed.pages[number - 1] for _, number in markers):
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
        entry["transactions"] = with_lines
    elif statement_id == "dbs-current-2026-02":  # the number is seen on the later pages only
        if markers[0][1] == 1:
            del entry["account_number"]
    elif statement_id == "uob-credit-card-2026-01":
        for row in rows:  # purchases printed without a sign, taken as money in
            row["direction"] = turned[row["direction"]]
        # the last rows as those of a supplementary card, which has a number of its own and no balance
        entry["transactions"] = rows[:-2]
        supplement = {
            "account_number": "0000-0000-0000-9999",
            "card": True,
            "currency": "SGD",
            "transactions": rows[-2:],
        }
        reply["accounts"].append(supplement)
    elif statement_id == "uob-credit-card-2026-02":  # not seen to be a card: what is owed looks like money held
        entry.update(card=False, currency=None)  # and its currency is said beside the rows only
    elif statement_id == "uob-credit-card-2026-03":  # "06 Mar" prints no year
        rows[0]["date"] = rows[0]["date"].replace("2026", "2024")
    elif statement_id == "citibank-usd-2026-01":  # JSON numbers with a sign, and no direction
        for row, printed_row in zip(rows, LEDGER.listed(STATEMENTS[statement_id]), strict=True):
            row.update(amount=float(printed_row[0].amount), direction=None, balance_after=float(row["balance_after"]))
        entry.update(opening_balance=float(entry["opening_balance"]), closing_balance=float(entry["closing_balance"]))
    elif statement_id == "ocbc-savings-2026-01":
        del rows[-1]
    elif statement_id == "moomoo-2026-01":  # the total of the holdings, taken for the balance of cash
        total = f"{sum(of.market_value for of in STATEMENTS[statement_id].positions):.2f}"
        entry.update(opening_balance="1000.00", closing_balance=total)
    return reply


def test_what_the_pages_show_to_be_wrong_is_put_right_and_what_is_lost_is_said(start, sign_in, work, model, read_files):
    model.sees = reader(careless_reading_of)
    app = sign_in(start())
    work(**model.settings)
    careless = [
        "dbs-current-2026-01",
        "dbs-current-2026-02",
        "uob-credit-card-2026-01",
        "uob-credit-card-2026-02",
        "uob-credit-card-2026-03",
        "citibank-usd-2026-01",
        "ocbc-savings-2026-01",
        "moomoo-2026-01",
    ]
    for name in careless:
        upload(app, f"{name}.pdf", FILES[name])
    assert {item["stage"] for item in read_files(app).values()} == {"read"}

    lost = expected_rows("ocbc-savings-2026-01")[-1]
    expected = {f"{name}.pdf": expected_rows(name) for name in careless if expected_rows(name)}
    expected["ocbc-savings-2026-01.pdf"] = expected_rows("ocbc-savings-2026-01")[:-1]
    assert rows_of(app) == expected
    # The total that was taken for the balance of cash is kept as it was read, and said not to add up.
    broker = STATEMENTS["moomoo-2026-01"]
    total = sum(of.market_value for of in broker.positions)
    taken = [
        ("closing", f"{total:.4f}", "USD", broker.end.isoformat()),
        ("opening", "1000.0000", "USD", broker.start.isoformat()),
    ]
    expected = {f"{name}.pdf": [expected_header(name)] for name in careless}
    expected["moomoo-2026-01.pdf"] = [(*expected_header("moomoo-2026-01")[:3], taken)]
    assert headers_of(app) == expected
    gap = f"-{lost[3]}" if lost[2] == "out" else lost[3]
    checks = {
        f"{name}.pdf": [(expected_rows(name)[0][4], gap if name == "ocbc-savings-2026-01" else "0.0000")]
        for name in careless
        if expected_rows(name)
    }
    checks["moomoo-2026-01.pdf"] = [("USD", f"{total - 1000:.4f}")]
    assert checks_of(app) == checks


def bound_together(*names: str) -> bytes:
    """One PDF of the pages of several statements, as a bank sends a consolidated statement."""
    together = pypdfium2.PdfDocument.new()
    for name in names:
        together.import_pages(pypdfium2.PdfDocument(FILES[name]))
    out = io.BytesIO()
    together.save(out)
    return out.getvalue()


def test_the_accounts_of_one_file_keep_their_own_rows_and_balances(start, sign_in, work, model, read_files):
    # A card and two bank accounts, five pages: the last account's balances and rows are read by different calls.
    names = ["uob-credit-card-2026-01", "ocbc-savings-2026-01", "dbs-savings-2026-01"]
    calls: list[list[tuple[int, int]]] = []

    def consolidated(markers) -> dict:
        reply = reading_of(markers) | {"institution": "Sample Bank"}
        entry = reply["accounts"][-1]
        if not calls:  # the first page of the last account, with no row on it: a digit of its number is misread
            entry["account_number"] = entry["account_number"].replace("082-3", "882-3")
        else:  # no balance is reported of its later pages
            del entry["opening_balance"], entry["closing_balance"]
        calls.append(markers)
        return reply

    model.sees = reader(consolidated)
    app = sign_in(start())
    work(**model.settings)
    upload(app, "all.pdf", bound_together(*names))
    assert read_files(app)["all.pdf"]["stage"] == "read"
    assert len(calls) == 2

    headers = [expected_header(name) for name in names]
    assert headers_of(app) == {"all.pdf": [(number, "Sample Bank", card, ends) for number, _, card, ends in headers]}
    assert rows_by_account(app) == {
        ("all.pdf", expected_header(name)[0]): [row[1:] for row in expected_rows(name)] for name in names
    }
    assert [row["position"] for row in app.get("/source-rows").json()["items"]] == [
        *range(1, sum(len(expected_rows(name)) for name in names) + 1)
    ]
    assert checks_of(app) == {"all.pdf": [("SGD", "0.0000")] * 3}
    assert_no_whole_number_is_kept(app)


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


@pytest.mark.uc("UC-08")
def test_pictures_and_scans_are_read_like_pages(start, sign_in, work, model, read_files):
    lines = [
        {"date": "2026-04-03", "description": "CORNER SHOP", "amount": "20.00", "direction": "OUT", "currency": "SGD"},
        {"date": "09/04/2026", "description": "CONVERSION", "reference": "REF 12", "amount": "25.00",
         "direction": "CR", "currency": "USD"},
    ]  # fmt: skip
    balances = [
        {"currency": "SGD", "opening": "100.00", "closing": "80.00"},
        {"currency": "USD", "opening": "50.00", "closing": "75.00"},
    ]
    two_currencies = {
        "period_start": "2026-04-01",
        "period_end": "2026-04-30",
        "accounts": [{"account_number": "901-22-7", "balances": balances, "transactions": lines}],
    }
    marked = "dbs-savings-2026-01"  # its page of notices stands for a page that the ledger does not print

    model.sees = reader(lambda markers: two_currencies if statement_of(markers) == marked else reading_of(markers))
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
    ends = [
        ("closing", "80.0000", "SGD", end_day),
        ("closing", "75.0000", "USD", end_day),
        ("opening", "100.0000", "SGD", start_day),
        ("opening", "50.0000", "USD", start_day),
    ]
    assert headers_of(app)["currencies.png"] == [("1227", None, False, ends)]
    assert checks_of(app)["currencies.png"] == [("SGD", "0.0000"), ("USD", "0.0000")]
    # A scan is drawn larger than a page of text, and as a JPEG when it is too heavy as a PNG.
    drawn = {statement_of([read_marker(pictures[0])]): pictures[0] for pictures in model.pictures}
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


CANNOT_OPEN = "This file cannot be opened as a PDF. It may be damaged."
UNUSABLE = "The AI model gave an answer that cannot be used."
NOTHING = "No transaction and no balance was found in this file."


def test_a_statement_that_cannot_be_read_ends_with_a_reason(start, sign_in, work, model, read_files):
    notices = saved(page_picture("dbs-current-2026-01", page=4), "PNG")
    replies = {
        "dbs-current-2026-01": {"accounts": []},
        "dbs-current-2026-02": "I cannot tell.",
        # The reply ends early: a whole account inside it is not the statement.
        "dbs-current-2026-03": '{"accounts": [{"account_number": "012-804417-5", "transactions": []},',
    }
    model.sees = reader(lambda markers: replies[statement_of(markers)])
    unreadable = {
        "broken.pdf": (b"%PDF-1.7 invented", CANNOT_OPEN),
        "locked.pdf": (made(encrypt="invented password"), "This PDF is locked with a password."),
        "broken.png": (b"invented picture", "This picture cannot be opened. It may be damaged."),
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
    assert len(model.pictures) == len(replies)  # a file that is not opened is not sent anywhere
