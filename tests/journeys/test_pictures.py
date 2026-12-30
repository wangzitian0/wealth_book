"""A statement names no payee for a cheque; the picture of the cheque in the file does. The product looks at the
pictures after the reports are there, while the token budget of the upload lasts. Every name is invented."""

import io
import json
from decimal import Decimal

import pytest
from conftest import Breaks
from household_books import report
from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from test_to_confirm import LAYOUT, export, payers, say, upload_all

# What the statement prints: day, text, amount, way.
ROWS = [
    ("2026-03-02", "PAY ACME", "1000.00", "IN"),
    ("2026-03-03", "DEPOSIT", "300.00", "IN"),
    ("2026-03-05", "CHECK 101", "120.00", "OUT"),
    ("2026-03-06", "CHECK 102", "120.00", "OUT"),
    ("2026-03-09", "CHECK 103", "45.00", "OUT"),
    ("2026-03-10", "CHECK 104", "45.00", "OUT"),
    ("2026-03-12", "WIRE 7781", "5000.00", "OUT"),
    # The printed line already says something of these two.
    ("2026-03-16", "TICKET SHOP 888", "200.00", "OUT"),
    ("2026-03-17", "BOOK STORE 889", "30.00", "OUT"),
]
# What the pictures say. The number tells the two cheques of 120.00 apart. The others name no row or two.
PICTURES = [
    {"number": "102", "amount": "$120.00", "date": "2026-03-06", "payee": "Green Field", "memo": "pitch"},
    {"number": "101", "amount": "120.00", "date": "2026-03-05", "payee": "City League", "memo": "fees"},
    {"number": "", "amount": "45.00", "date": "2026-03-09", "payee": "Either Of Two"},
    {"number": "900", "amount": "999.00", "date": "2026-03-09", "payee": "No Such Row"},
    # A deposit slip of the holder: it does not say who paid.
    {"number": "", "amount": "300.00", "date": "2026-03-03", "payee": "Our Own Club", "payer": ""},
    {"number": "888", "amount": "200.00", "date": "2026-03-16", "payee": "City League", "memo": "dues"},
    {"number": "889", "amount": "30.00", "date": "2026-03-17", "payee": "Unreadable Scrawl"},
]
# Read cut out, one of the memos reads otherwise.
CUT_OUT = [{**said, "memo": "pitch hire"} if said["number"] == "102" else said for said in PICTURES]
KNOWN = {
    "PAY ACME": "SALARY",
    "TICKET SHOP": "TRAVEL",
    "BOOK STORE": "SHOPPING",
    "Green Field": "HOUSING",
    "City League": "MEMBERSHIP",
}
# How each question of a look begins, and how many pictures it is asked with.
LOOKS = {"Which pages": 1, "Where on it": 1, "This is one page of a bank": 1, "These are parts": 2}


def pdf(title: str, *, pictures: bool = True) -> bytes:
    """A page of text and, on the next page, the drawn pictures of two cheques."""
    out = io.BytesIO()
    page = Canvas(out, pagesize=(595, 842), invariant=1)
    page.drawString(72, 770, f"{title} statement")
    if pictures:
        page.showPage()
        for place, words in enumerate(("Pay to City League 120.00", "Pay to Green Field 120.00")):
            cheque = Image.new("RGB", (800, 320), "white")
            ImageDraw.Draw(cheque).text((40, 140), words, fill="black")
            page.drawImage(ImageReader(cheque), 72, 610 - 200 * place, width=400, height=160)
    page.save()
    return out.getvalue()


def reading(number: str) -> dict:
    moved = sum(Decimal(amount) * (1 if way == "IN" else -1) for _, _, amount, way in ROWS)
    return {
        "institution": "Sample Bank",
        "period_start": "2026-03-01",
        "period_end": "2026-03-31",
        "accounts": [
            {
                "account_number": number,
                "currency": "SGD",
                "opening_balance": "10000.00",
                "closing_balance": str(Decimal("10000.00") + moved),
                "transactions": [
                    {"date": day, "description": text, "amount": amount, "direction": way}
                    for day, text, amount, way in ROWS
                ],
            }
        ],
    }


def a_model_of_the_cheques(model, *, boxes: object = None) -> None:
    """Reads the statement of each file, knows the payers of `KNOWN`, and reads `PICTURES` on the second page."""

    def judges(listed: list[dict]) -> list[dict]:
        def category(of: dict) -> str:
            words = of.get("picture", of["text"])
            return next((said for name, said in KNOWN.items() if name in words), "TO_CONFIRM")

        return [{"index": of["index"], "category": category(of), "why": "as written"} for of in listed]

    model.judges = judges
    # The person says which file is which; the words are the only thing that tells the model. March says nothing.
    model.says('"Plain"', reading("5678"))
    model.says('"April"', reading("9012"))
    model.says("pages of a statement", reading("1234"))
    model.says("Which pages show", "[1]")  # of the pages with a picture, the first
    model.says("Where on it", [[121, 86, 793, 276], [121, 323, 793, 513]] if boxes is None else boxes)
    model.says("This is one page of a bank statement", PICTURES)
    model.says("These are parts of one page", f"```json\n{json.dumps(CUT_OUT)}\n```")
    model.says("Date,Details,Amount", LAYOUT)


def looks(model) -> list[str]:
    """The questions of the looks so far, each with its number of pictures."""
    return sorted(
        f"{start}, {drawn} drawn" for prompt, drawn in list(model.shown) for start in LOOKS if start in prompt
    )


ONE_FILE = sorted(f"{start}, {drawn} drawn" for start, drawn in LOOKS.items())


def another(month: str) -> dict[str, bytes]:
    """A later export without pictures. After it the product looks again."""
    day = f"2026-{month}"
    opening, closing = {"04": ("0.00", "7.00"), "05": ("7.00", "14.00"), "06": ("14.00", "21.00")}[month]
    content = export(
        "Other account of", "9-000-111", f"{day}-01", f"{day}-28", opening, closing, f"{day}-02,PAY ACME,7"
    )
    return {f"{month}.csv": content}


def budget(app, tokens: int) -> None:
    saved = app.patch("/settings", json={"look_budget_tokens": tokens})
    assert saved.status_code == 200 and saved.json()["look_budget_tokens"] == tokens, saved.text


def categories(app) -> dict[str, str]:
    """What each movement of the books was, by its printed text."""
    return {of["text"]: point["category"] for point in payers(app).values() for of in point["movements"]}


def rows(app) -> dict[str, dict]:
    """The rows of the newest reading of each file, by their text."""
    return {of["text"]: of for of in app.get("/source-rows").json()["items"]}


@pytest.fixture
def app(start, sign_in, work, model):
    app = sign_in(start())
    work(**model.settings)
    return app


@pytest.mark.uc("UC-11")
def test_a_cheque_is_named_by_its_picture(app, model, read_files):
    a_model_of_the_cheques(model)

    files = upload_all(app, read_files, {"march.pdf": pdf("March")})

    assert categories(app) == {
        "PAY ACME": "SALARY",
        "DEPOSIT": "TO_CONFIRM",
        "CHECK 101": "MEMBERSHIP",
        "CHECK 102": "HOUSING",
        "CHECK 103": "TO_CONFIRM",
        "CHECK 104": "TO_CONFIRM",
        "WIRE 7781": "TO_CONFIRM",
        # The picture says more than the printed line, and one that the model cannot judge takes nothing away.
        "TICKET SHOP 888": "MEMBERSHIP",
        "BOOK STORE 889": "SHOPPING",
    }
    found = rows(app)
    assert [found[f"CHECK {number}"]["picture"] for number in (101, 102, 103)] == [
        "paid to City League, for fees",
        "paid to Green Field, for pitch / pitch hire",
        "",
    ]
    assert found["DEPOSIT"]["picture"] == ""
    # The payer of the list is whom the picture names.
    assert payers(app)["City League", "MEMBERSHIP"]["amount"] == "320.0000"
    spent = report(app, "income-statement", start_date="2026-03-01", end_date="2026-03-31")
    assert (Decimal(spent["total_income"]), Decimal(spent["total_expenses"])) == (1300, 5560)
    # A line of a report opens its rows with what the pictures say of them.
    [line] = [of for of in spent["expenses"] if of["category"] == "HOUSING"]
    of_line = {"account_id": line["account_id"], "currency": line["source_currency"]}
    opened = report(app, "income-statement/entries", start_date="2026-03-01", end_date="2026-03-31", **of_line)
    [behind] = opened["items"]
    assert [of["row"]["picture"] for of in behind["sources"]] == ["paid to Green Field, for pitch / pitch hire"]
    assert looks(model) == ONE_FILE

    # The same reading is not looked at twice. A file that is read again is.
    upload_all(app, read_files, another("05"))
    assert looks(model) == ONE_FILE
    assert app.post(f"/files/{files['march.pdf']['id']}/reading").status_code == 202
    upload_all(app, read_files, {})
    assert looks(model) == sorted(2 * ONE_FILE)
    assert categories(app)["CHECK 102"] == "HOUSING" and rows(app)["CHECK 102"]["picture"]


@pytest.mark.uc("UC-11", "UC-18")
def test_the_words_of_a_person_win_over_a_picture(app, model, read_files):
    a_model_of_the_cheques(model)
    budget(app, 0)
    upload_all(app, read_files, {"march.pdf": pdf("March")})
    assert looks(model) == [] and categories(app)["CHECK 101"] == "TO_CONFIRM"

    # Said of one movement before the look.
    say(app, rows(app)["CHECK 101"]["id"], "DINING")
    budget(app, 100_000)
    upload_all(app, read_files, another("05"))

    def cheques() -> list[str]:
        return [categories(app)[f"CHECK {number}"] for number in (101, 102, 103)]

    assert cheques() == ["DINING", "HOUSING", "TO_CONFIRM"]
    # Said of the printed payer of all cheques: it wins over what the model said of the payee on a picture.
    say(app, rows(app)["CHECK 103"]["id"], "UTILITIES", for_payer=True)
    assert cheques() == ["DINING", "UTILITIES", "UTILITIES"]
    # Said of the payee that the picture names. Taken back, the word on the printed payer holds again.
    say(app, rows(app)["CHECK 102"]["id"], "TRAVEL", for_payer=True)
    assert cheques() == ["DINING", "TRAVEL", "UTILITIES"]
    say(app, rows(app)["CHECK 102"]["id"], None, for_payer=True)
    assert cheques() == ["DINING", "UTILITIES", "UTILITIES"]


@pytest.mark.uc("UC-11")
def test_the_looking_ends_with_the_budget(app, model, read_files):
    a_model_of_the_cheques(model)
    budget(app, 0)
    for name, content, note in (
        ("march.pdf", pdf("March"), None),
        ("plain.pdf", pdf("Plain", pictures=False), "Plain"),
        ("april.pdf", pdf("April"), "April"),
    ):
        data = {"note": note} if note else {}
        assert app.post("/files", files={"file": (name, content)}, data=data).status_code == 201
    upload_all(app, read_files, {})
    assert looks(model) == []
    # Nor with a budget, while the classification is off: a picture only says who to judge.
    budget(app, 100_000)
    assert app.patch("/settings", json={"ai_classification": False}).status_code == 200
    upload_all(app, read_files, another("04"))
    assert looks(model) == []
    assert app.patch("/settings", json={"ai_classification": True}).status_code == 200

    budget(app, 1)
    upload_all(app, read_files, another("05"))
    assert looks(model) == ONE_FILE  # one token is spent by the first file with a picture, and no file after it
    budget(app, 100_000)
    upload_all(app, read_files, another("06"))
    assert looks(model) == sorted(2 * ONE_FILE)  # the other one with pictures; the plain file costs no call


@pytest.mark.uc("UC-11")
def test_a_look_that_fails_changes_nothing(app, model, read_files):
    model.says("Which pages show", Breaks("["))
    a_model_of_the_cheques(model)
    budget(app, 0)
    files = upload_all(app, read_files, {"march.pdf": pdf("March")})
    data = {"note": "April"}
    assert app.post("/files", files={"file": ("april.pdf", pdf("April"))}, data=data).status_code == 201
    upload_all(app, read_files, {})

    def asked() -> int:
        return sum("Which pages" in prompt for prompt, _ in list(model.shown))

    budget(app, 100_000)
    upload_all(app, read_files, another("05"))

    # Both files were tried: the failure of one does not end the looking.
    assert files["march.pdf"]["stage"] == "read" and asked() % 2 == 0 and asked()
    assert [categories(app)[f"CHECK {number}"] for number in (101, 102)] == ["TO_CONFIRM", "TO_CONFIRM"]
    assert rows(app)["CHECK 101"]["picture"] == ""
    tried = asked()
    upload_all(app, read_files, another("06"))
    assert asked() == tried  # not asked again about the same reading
