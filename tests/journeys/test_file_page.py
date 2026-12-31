"""What the page of an uploaded file asks of the server: what the books say of each row, the pages beside them, what the
file does not name, a reading again with hints, and the history of the readings. The files are invented."""

import io
from decimal import Decimal

import pytest
from household_books import booked, report
from PIL import Image
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.pdfgen.canvas import Canvas
from test_csv import upload
from test_judge_again import categories, judged_again
from test_to_confirm import open_points, say

LAYOUT = {
    "header_line": 1,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "in",
    "currency": "SGD",
    "account_cell": [0, 1],
    "institution": "Invented Bank",
}
EVERYDAY = (
    b"Everyday account,111-222-333\nDate,Details,Amount\n2026-02-02,PAY ACME,3000.00\n"
    b"2026-02-05,KOPI CORNER,-6.00\n2026-02-06,TRANSFER TO SAVINGS,-500.00\n2026-02-09,KOPI CORNER,-7.00\n"
)
SAVINGS = b"Savings account,444-555-666\nDate,Details,Amount\n2026-02-06,TRANSFER FROM EVERYDAY,500.00\n"
SAID = {"PAY ACME": "SALARY", "TRANSFER TO SAVINGS": "TRANSFER", "TRANSFER FROM EVERYDAY": "TRANSFER"}


def judges(payers: list[dict]) -> list[dict]:
    return [{"index": of["index"], "category": SAID.get(of["text"], "TO_CONFIRM"), "why": "printed"} for of in payers]


def book_rows(app, file_id: str) -> list[dict]:
    found = app.get("/book-rows", params={"file_id": file_id})
    assert found.status_code == 200, found.text
    return found.json()["items"]


def test_each_row_of_a_file_says_what_the_books_make_of_it(start, sign_in, work, model):
    model.judges = judges
    model.says("Everyday account", LAYOUT)
    model.says("Savings account", LAYOUT)
    work(**model.settings)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    everyday = upload(app, "everyday.csv", EVERYDAY)
    savings = upload(app, "savings.csv", SAVINGS)
    booked(app)

    ids = [row["id"] for row in app.get("/source-rows", params={"file_id": everyday}).json()["items"]]
    rows = book_rows(app, everyday)
    assert [row["row_id"] for row in rows] == ids  # in the order of the file
    said = [(row["category"], row["by_person"], row["single"], row["typed"]) for row in rows]
    assert said == [
        ("SALARY", False, False, False),
        ("TO_CONFIRM", False, False, False),
        ("TRANSFER", False, False, False),
        ("TO_CONFIRM", False, False, False),
    ]
    [_, kopi, moved, _] = rows
    assert moved["transfer"] == {"file_id": savings, "account": "Invented Bank 5666", "day": "2026-02-06"}
    assert [row["transfer"] for row in rows if row is not moved] == [None, None, None]
    assert book_rows(app, savings)[0]["transfer"] == {
        "file_id": everyday,
        "account": "Invented Bank 2333",
        "day": "2026-02-06",
    }

    def say(category: str | None, for_payer: bool) -> list[tuple]:
        word = {"row_id": kopi["row_id"], "category": category, "for_payer": for_payer}
        assert app.put("/judgements", json={"items": [word]}).status_code == 204
        return [(row["category"], row["by_person"], row["single"]) for row in book_rows(app, everyday)[1::2]]

    assert say("DINING", True) == [("DINING", True, False), ("DINING", True, False)]
    assert say("GROCERIES", False) == [("GROCERIES", True, True), ("DINING", True, False)]
    assert say(None, False) == [("DINING", True, False), ("DINING", True, False)]
    assert say(None, True) == [("TO_CONFIRM", False, False), ("TO_CONFIRM", False, False)]

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.get("/book-rows", params={"file_id": everyday}).status_code == 404


def sheets(*texts: str, password: str | None = None) -> bytes:
    """A PDF with one page for each text."""
    out = io.BytesIO()
    canvas = Canvas(out, encrypt=StandardEncryption(password) if password else None, invariant=1)
    for text in texts:
        canvas.drawString(72, 720, text)
        canvas.showPage()
    canvas.save()
    return out.getvalue()


def width(response) -> int:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("image/"), response.headers
    return Image.open(io.BytesIO(response.content)).width


def test_the_pages_of_a_file_are_shown_as_pictures(start, sign_in):
    app = sign_in(start(REGISTRATION_OPEN="true"))
    two = upload(app, "two.pdf", sheets("Page one", "Page two"))
    photo = io.BytesIO()
    Image.new("RGB", (60, 40), "white").save(photo, "JPEG")
    picture = upload(app, "slip.jpg", photo.getvalue())
    csv = upload(app, "everyday.csv", EVERYDAY)

    assert app.get(f"/files/{two}/pages").json() == {"shown": 2, "count": 2}
    assert [width(app.get(f"/files/{two}/pages/{page}")) > 600 for page in (1, 2)] == [True, True]
    assert app.get(f"/files/{two}/pages/3").status_code == 404
    assert app.get(f"/files/{picture}/pages").json() == {"shown": 1, "count": 1}
    assert width(app.get(f"/files/{picture}/pages/1")) == 60
    assert app.get(f"/files/{picture}/pages/2").status_code == 404
    assert app.get(f"/files/{csv}/pages").json() == {"shown": 0, "count": 0}
    assert app.get(f"/files/{csv}/pages/1").status_code == 404

    locked = upload(app, "locked.pdf", sheets("Secret", password="s3same open"))
    refused = app.get(f"/files/{locked}/pages")
    assert (refused.status_code, refused.json()["detail"]) == (422, "This PDF is locked with a password.")

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    for path in ("pages", "pages/1"):
        assert other.get(f"/files/{two}/{path}").status_code == 404


def test_a_person_names_the_bank_of_a_file_also_one_that_no_file_names(start, sign_in, work, model):
    model.says("Everyday account", {key: value for key, value in LAYOUT.items() if key != "institution"})
    work(**model.settings)
    app = sign_in(start())
    given = {"institution": "Kite Credit Union"}
    sent = app.post("/files", files={"file": ("everyday.csv", EVERYDAY)}, data=given)
    assert sent.status_code == 201, sent.text
    file_id = sent.json()["id"]
    booked(app)

    def named() -> tuple[str | None, str]:
        [header] = app.get("/file-headers", params={"file_id": file_id}).json()["items"]
        return header["institution"], header["book_account"]

    assert named() == ("Kite Credit Union", "Kite Credit Union 2333")
    assert app.post(f"/files/{file_id}/reading", json={"institution": "Heron Bank"}).status_code == 202
    booked(app)
    assert named() == ("Heron Bank", "Heron Bank 2333")
    assert app.post(f"/files/{file_id}/reading", json={"institution": None}).status_code == 202
    booked(app)
    assert named() == (None, "2333")


FOREIGN = b"Travel account,777-000-111\nDate,Details,Amount\n2026-02-10,HOTEL LUMO,-200.00\n"
LOOSE = b"Wallet export,mine\nDate,Details,Amount\n2026-03-02,STALL 9,-4.00\n"
JAR = b"Jar export,kitchen\nDate,Details,Amount\n2026-03-03,STALL 9,-5.00\n"


def test_what_a_file_does_not_name_is_asked_and_the_answer_books_it(start, sign_in, work, model):
    unnamed = {key: value for key, value in LAYOUT.items() if key not in ("account_cell", "institution")}
    model.judges = judges
    model.says("Travel account", {key: value for key, value in LAYOUT.items() if key != "currency"})
    model.says("Wallet export", unnamed)
    model.says("Jar export", unnamed | {"currency": "SGD"})
    work(**model.settings)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    foreign, loose, jar = (
        upload(app, name, content)
        for name, content in (("foreign.csv", FOREIGN), ("loose.csv", LOOSE), ("jar.csv", JAR))
    )
    booked(app)

    def asks() -> dict[str, list[str]]:
        return {of["name"]: of["asks"] for of in app.get("/files", params={"limit": 500}).json()["items"]}

    def open_questions() -> list[tuple]:
        found = app.get("/to-confirm").json()["items"]
        return sorted(
            (of["kind"], of["name"], of["currency"]) for of in found if of["kind"] in ("currency", "which_account")
        )

    def held(file_id: str) -> tuple[str, str]:
        [header] = app.get("/file-headers", params={"file_id": file_id}).json()["items"]
        [account] = [of for of in app.get("/accounts").json()["items"] if of["name"] == header["book_account"]]
        return account["name"], account["currency"]

    # The base currency was taken for the one that names none, and two name no account.
    assert asks() == {"foreign.csv": ["currency"], "loose.csv": ["which_account"], "jar.csv": ["which_account"]}
    assert open_questions() == [
        ("currency", "foreign.csv", "SGD"),
        ("which_account", "jar.csv", "SGD"),
        ("which_account", "loose.csv", "SGD"),
    ]
    assert app.get(f"/files/{foreign}").json()["asks"] == ["currency"]
    assert held(foreign) == ("Invented Bank 0111", "SGD")
    read = len(model.prompts)

    assert app.patch(f"/files/{foreign}", json={"currency": "XQQ"}).status_code == 422
    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.patch(f"/files/{foreign}", json={"currency": "JPY"}).status_code == 404

    answered = app.patch(f"/files/{foreign}", json={"currency": "JPY"})
    assert answered.status_code == 204, answered.text
    assert held(foreign) == ("Invented Bank 0111", "JPY")  # before the answer is back
    assert asks()["foreign.csv"] == []

    # A bank answers for one, and for the other that it is rightly where the books put it.
    assert app.patch(f"/files/{loose}", json={"institution": "Kite Credit Union"}).status_code == 204
    assert held(loose)[0] == "Kite Credit Union"
    own = next(of["id"] for of in app.get("/accounts").json()["items"] if jar in of["file_ids"])
    assert app.patch(f"/files/{jar}", json={"account_id": own}).status_code == 204
    assert asks() == {"foreign.csv": [], "loose.csv": [], "jar.csv": []}
    assert open_questions() == []
    assert len(model.prompts) == read  # no file is read again


def test_where_a_file_is_of_no_account_yet_the_person_makes_one_and_says_so(start, sign_in, work, model):
    unnamed = {key: value for key, value in LAYOUT.items() if key not in ("account_cell", "institution")}
    model.judges = judges
    model.says("Wallet export", unnamed)
    model.says("Jar export", unnamed | {"currency": "SGD"})
    work(**model.settings)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    loose, jar = upload(app, "loose.csv", LOOSE), upload(app, "jar.csv", JAR)
    booked(app)

    def made(name: str, type_: str, kind: str, currency: str = "SGD") -> str:
        given = {"name": name, "type": type_, "currency": currency, "kind": kind}
        answer = app.post("/accounts", json=given)
        assert answer.status_code == 201, answer.text
        return answer.json()["id"]

    def accounts() -> dict[str, dict]:
        return {of["id"]: of for of in app.get("/accounts").json()["items"]}

    def asked() -> list[str]:
        found = app.get("/to-confirm").json()["items"]
        return sorted(of["name"] for of in found if of["kind"] == "which_account")

    def owed_and_held(day: str) -> tuple[Decimal, Decimal]:
        sheet = app.get("/reports/balance-sheet", params={"as_of_date": day}).json()
        assert sheet["is_balanced"]
        return Decimal(sheet["total_liabilities"]), Decimal(sheet["total_assets"])

    assert asked() == ["jar.csv", "loose.csv"]
    wallet = made("Wallet", "liability", "card")
    assert app.patch(f"/files/{loose}", json={"account_id": wallet}).status_code == 204
    assert asked() == ["jar.csv"]
    found = accounts()[wallet]
    assert (found["name"], found["type"], found["nature"], found["file_ids"]) == (
        "Wallet",
        "liability",
        "card",
        [loose],
    )
    [header] = app.get("/file-headers", params={"file_id": loose}).json()["items"]
    assert header["book_account"] == "Wallet"
    assert owed_and_held("2026-03-31")[0] == 4  # what the file paid out is owed on the card
    # A file can be said to be of it when it is added, and another account can be said after.
    given = {"file": ("jar-again.csv", JAR.replace(b"03-03", b"03-04"))}
    sent = app.post("/files", files=given, data={"account_id": wallet})
    assert sent.status_code == 201, sent.text
    second = sent.json()["id"]
    booked(app)
    assert accounts()[wallet]["file_ids"] == sorted([loose, second])
    assert app.patch(f"/files/{jar}", json={"account_id": wallet}).status_code == 204
    assert asked() == [] and len(accounts()[wallet]["file_ids"]) == 3
    # Its files are not left with no account.
    assert app.delete(f"/accounts/{wallet}").status_code == 409
    for file_id in (loose, jar, second):
        assert app.patch(f"/files/{file_id}", json={"account_id": None}).status_code == 204
    assert accounts()[wallet]["file_ids"] == [] and asked() != []
    assert app.delete(f"/accounts/{wallet}").status_code == 204

    fees = made("Fees", "expense", "operating_expense")
    assert app.patch(f"/files/{jar}", json={"account_id": fees}).status_code == 422
    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    theirs = other.post("/accounts", json={"name": "Tin", "type": "asset", "currency": "SGD"}).json()["id"]
    assert app.patch(f"/files/{jar}", json={"account_id": theirs}).status_code == 404


@pytest.mark.uc("UC-10")
def test_a_file_is_read_again_with_keywords_pages_and_a_note(start, sign_in, work, model, read_files):
    paid = {"date": "2026-02-03", "description": "BOOK SHOP", "amount": "12.00", "direction": "OUT"}
    account = {"account_number": "777-888-999", "currency": "SGD", "transactions": [paid]}
    model.sees = lambda pictures: {"institution": "Invented Bank", "accounts": [account]}
    work(**model.settings)
    app = sign_in(start())
    statement = upload(app, "statement.pdf", sheets("Page one", "Page two"))
    booked(app)

    def read_with(said: dict | None) -> tuple[str, list[int]]:
        """Read again: what the model was asked, and how wide each page was that it saw."""
        sent = app.post(f"/files/{statement}/reading", json=said)
        assert sent.status_code == 202, sent.text
        read_files(app)
        booked(app)
        return model.prompts[-1], [Image.open(io.BytesIO(page)).width for page in model.pictures[-1]]

    plain = [Image.open(io.BytesIO(page)).width for page in model.pictures[-1]]
    assert "Keywords:" not in model.prompts[-1] and plain[0] == plain[1]

    hints = {"keywords": ["INTEREST", "annual fee"], "pages": [2], "note": "Page 2 is faint"}
    asked, widths = read_with(hints)
    assert 'Page 2 is faint Keywords: ["INTEREST", "annual fee"] Target pages: [2]' in asked
    assert widths[0] == plain[0] and widths[1] > plain[1] * 1.3  # the page that was named is drawn larger
    # It holds over every reading, until it is taken back.
    assert read_with(None) == (asked, widths)
    again, widths = read_with({"keywords": [], "pages": None, "note": None})
    assert "Keywords:" not in again and "Page 2" not in again and widths == plain

    for refused in ({"keywords": ["x" * 65]}, {"keywords": ["a"] * 21}, {"pages": [0]}, {"pages": list(range(1, 27))}):
        assert app.post(f"/files/{statement}/reading", json=refused).status_code == 422, refused


@pytest.mark.uc("UC-03")
def test_a_file_that_could_go_on_with_two_accounts_is_counted_once_while_it_is_asked(start, sign_in, work, model):
    months = [("10", "31", "777-888-6021", 1000), ("11", "30", None, 900), ("12", "31", "999-888-7777", 800)]
    work(**model.settings)
    app = sign_in(start())
    files = {}
    for month, last, number, opening in months:
        row = {"date": f"2026-{month}-05", "description": "CORNER BAKERY", "amount": "100.00", "direction": "OUT"}
        account = {"account_number": number, "currency": "SGD", "transactions": [row]}
        account |= {"opening_balance": f"{opening}.00", "closing_balance": f"{opening - 100}.00"}
        said = {"institution": "Invented Bank", "period_start": f"2026-{month}-01", "accounts": [account]}
        model.sees = lambda pictures, said=said | {"period_end": f"2026-{month}-{last}"}: said
        files[month] = upload(app, f"{month}.pdf", sheets(month))
        booked(app)

    def total(day: str) -> Decimal:
        sheet = report(app, "balance-sheet", as_of_date=day)
        assert sheet["is_balanced"], sheet
        return Decimal(sheet["total_assets"])

    # November goes on from 6021 and is gone on from by 7777: it stays where it was before December came.
    assert (total("2026-11-30"), total("2026-12-31")) == (800, 1500)
    asked = [(of["kind"], of["name"]) for of in open_points(app) if of["kind"] == "which_account"]
    assert asked == [("which_account", "11.pdf")]
    holds = {of["name"]: of["file_ids"] for of in app.get("/accounts").json()["items"] if of["file_ids"]}
    assert set(holds) == {"Invented Bank 6021", "Invented Bank 7777"}
    assert files["11"] in holds["Invented Bank 6021"]

    own = next(of["id"] for of in app.get("/accounts").json()["items"] if of["name"] == "Invented Bank 6021")
    assert app.patch(f"/files/{files['11']}", json={"account_id": own}).status_code == 204
    assert (total("2026-11-30"), total("2026-12-31")) == (800, 1500)
    assert [of for of in open_points(app) if of["kind"] == "which_account"] == []


def judged_as(said: dict[str, str]):
    """A model that says of each payer what `said` says of it."""
    return lambda listed: [{"index": of["index"], "category": said[of["text"]], "why": "printed"} for of in listed]


@pytest.mark.uc("UC-10")
def test_a_hint_brings_the_row_that_was_missed_and_the_payers_can_be_judged_anew(
    start, sign_in, work, model, read_files
):
    shop = {"date": "2026-02-03", "description": "BOOK SHOP", "amount": "12.00", "direction": "OUT"}
    fee = {"date": "2026-02-28", "description": "CARD FEE", "amount": "30.00", "direction": "OUT"}

    def statement(*rows: dict) -> dict:
        printed = {"opening_balance": "100.00", "closing_balance": "58.00"}
        account = {"account_number": "777-888-999", "currency": "SGD", "transactions": list(rows)} | printed
        return {"institution": "Invented Bank", "accounts": [account]}

    # The reading misses the fee each time it looks, until the person names what the page prints.
    model.sees = lambda pictures: statement(shop)
    model.says('Keywords: ["CARD FEE"]', statement(shop, fee))
    model.judges = judged_as({"BOOK SHOP": "TO_CONFIRM", "CARD FEE": "TO_CONFIRM"})
    work(**model.settings)
    app = sign_in(start())
    file_id = upload(app, "statement.pdf", sheets("Page one", "Page two"))
    booked(app)

    def spent() -> dict[str, Decimal]:
        found = report(app, "income-statement", start_date="2026-02-01", end_date="2026-02-28")
        apart = {name: Decimal(found[name]) for name in ("unexplained", "statement_difference")}
        return {of["name"]: Decimal(of["amount"]) for of in found["expenses"]} | {
            name: of for name, of in apart.items() if of
        }

    def stand() -> tuple:
        """The lines of the file, what the income statement of its month says was spent on what, and the open money."""
        rows = app.get("/source-rows", params={"file_id": file_id}).json()["items"]
        unexplained = [Decimal(of["amount"]) for of in open_points(app) if of["kind"] == "difference"]
        return [row["text"] for row in rows], spent(), unexplained

    assert stand() == (["BOOK SHOP"], {"Expense - To Confirm": 12, "statement_difference": -30}, [30])

    assert app.post(f"/files/{file_id}/reading", json={"keywords": ["CARD FEE"], "pages": [2]}).status_code == 202
    read_files(app)
    booked(app)
    assert stand() == (["BOOK SHOP", "CARD FEE"], {"Expense - To Confirm": 42}, [])
    again, first = app.get(f"/files/{file_id}/readings").json()["items"]
    assert [(of["rows"], of["keywords"], of["pages"]) for of in (first, again)] == [
        (1, [], []),
        (2, ["CARD FEE"], [2]),
    ]
    assert [of["difference"] for of in first["accounts"] + again["accounts"]] == ["-30.0000", "0.0000"]

    # Classification runs again on its own: what a person said stays, the rest follows the model.
    rows = app.get("/source-rows", params={"file_id": file_id}).json()["items"]
    say(app, rows[0]["id"], "EDUCATION", for_payer=True)
    model.judges = judged_as({"BOOK SHOP": "SHOPPING", "CARD FEE": "FEES"})
    read_before = len(model.pictures)
    assert judged_again(app) == {"running": False, "judged": 1}
    assert categories(app) == {"BOOK SHOP": ("EDUCATION", True), "CARD FEE": ("FEES", False)}
    assert spent() == {"Expense - Education": 12, "Expense - Fees": 30}
    assert len(model.pictures) == read_before  # no page is read for it


def test_each_attempt_to_read_a_file_is_kept_with_what_it_found(start, sign_in, work, model, read_files):
    paid = {"date": "2026-02-03", "description": "BOOK SHOP", "amount": "12.00", "direction": "OUT"}
    account = {"account_number": "777-888-999", "currency": "SGD", "transactions": [paid]}

    def statement(closing: str) -> dict:
        printed = account | {"opening_balance": "100.00", "closing_balance": closing}
        return {"institution": "Invented Bank", "accounts": [printed]}

    work(**model.settings)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    file_id = upload(app, "statement.pdf", sheets("Page one"))  # the model cannot tell: it fails
    assert read_files(app)["statement.pdf"]["stage"] == "failed"

    def read_again(reply: dict, said: dict | None = None) -> list[dict]:
        model.sees = lambda pictures: reply
        assert app.post(f"/files/{file_id}/reading", json=said).status_code == 202
        read_files(app)
        booked(app)
        found = app.get(f"/files/{file_id}/readings")
        assert found.status_code == 200, found.text
        return found.json()["items"]

    read_again(statement("90.00"))  # 2.00 more than the rows leave
    third, second, first = read_again(statement("88.00"), {"note": "The fee is on page 1", "keywords": ["fee"]})

    assert first["reason"] == "The AI model gave an answer that cannot be used."
    assert (first["rows"], first["accounts"], first["model"], first["note"]) == (0, [], None, None)
    for reading, difference in ((second, "2.0000"), (third, "0.0000")):
        assert (reading["reason"], reading["rows"]) == (None, 1)
        assert reading["accounts"] == [
            {
                "account": "8999",
                "institution": "Invented Bank",
                "difference": difference,
                "currency": "SGD",
                "holdings": 0,
            }
        ]
    assert (second["note"], second["keywords"]) == (None, [])
    assert (third["note"], third["keywords"], third["pages"]) == ("The fee is on page 1", ["fee"], [])
    assert first["started_at"] < second["started_at"] < third["started_at"] <= third["ended_at"]

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.get(f"/files/{file_id}/readings").status_code == 404
