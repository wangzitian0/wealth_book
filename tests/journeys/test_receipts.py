"""A photo of a receipt: the payment is booked, and counted once when the statement of the account that paid lists it,
on its day or a few days after.

The pictures are blank; the stand-in model tells them apart by their width and answers what each one shows.
"""

import io

import pytest
from household_books import booked, report
from PIL import Image
from test_csv import upload
from test_reports import JANUARY, LAYOUT, figures, lines_of, sheet_of

BANK = (
    b"Everyday account of,555-000-111\n"
    b"From,2026-01-01,To,2026-01-31,Opening,500.00,Closing,3437.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-02,SALARY NOVA,3000.00\n"
    b"2026-01-21,CARD LANTERN NOODLE HSE SG,-19.00\n"
    b"2026-01-28,RENT,-44.00\n"
)
SAID = {
    "SALARY NOVA": "SALARY",
    "RENT": "HOUSING",
    "CARD LANTERN NOODLE HSE SG": "DINING",
    "LANTERN NOODLE HOUSE": "DINING",
    "HILL BAKERY": "DINING",
    "CORNER KIOSK": "GROCERIES",
    "GREENLEAF MARKET": "GROCERIES",
}


def photo(width: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, 400), "white").save(out, "PNG")
    return out.getvalue()


def receipt(shop: str, day: str, amount: str) -> dict:
    paid = {"date": day, "description": shop, "amount": amount, "direction": "OUT"}
    return {"receipt": True, "accounts": [{"currency": "SGD", "transactions": [paid]}]}


def a_model_of_the_photos(model, photos: dict[int, dict]) -> None:
    """`photos`: what the picture of each width shows."""
    model.judges = lambda payers: [
        {"index": of["index"], "category": SAID[of["text"]], "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    model.sees = lambda pictures: photos[Image.open(io.BytesIO(pictures[0])).width]


@pytest.mark.uc("UC-12")
def test_a_receipt_is_booked_and_counts_once_beside_its_statement(start, sign_in, work, model, read_files):
    # Two dinners at one shop, of one day and amount, and the bank paid one of them; a receipt of cash; and a receipt
    # of the amount of the rent four days before it, which is too far to be the rent.
    photos = {
        300: receipt("LANTERN NOODLE HOUSE", "2026-01-19", "19.00"),
        310: receipt("LANTERN NOODLE HOUSE", "2026-01-19", "19.00"),
        320: receipt("CORNER KIOSK", "2026-01-09", "6.50"),
        330: receipt("GREENLEAF MARKET", "2026-01-24", "44.00"),
    }
    a_model_of_the_photos(model, photos)
    app = sign_in(start())
    work(**model.settings)
    for width in photos:
        upload(app, f"photo-{width}.png", photo(width))
    read_files(app)
    booked(app)

    def books() -> tuple[dict, list[tuple]]:
        sheet = sheet_of(app)
        assert sheet["is_balanced"]
        expenses = lines_of(report(app, "income-statement", **JANUARY)["expenses"])
        return {of["name"]: of["amount"] for of in sheet["assets"]}, expenses

    def asked() -> list[tuple]:
        found = app.get("/to-confirm").json()["items"]
        return sorted((of["name"], of["amount"]) for of in found if of["kind"] == "receipt")

    # Alone, nobody has said which account paid: each waits to be told, and none is counted.
    assert books() == ({}, [])
    assert asked() == [
        ("CORNER KIOSK", "6.5000"),
        ("GREENLEAF MARKET", "44.0000"),
        ("LANTERN NOODLE HOUSE", "19.0000"),
        ("LANTERN NOODLE HOUSE", "19.0000"),
    ]
    accounts = app.get("/accounts").json()["items"]
    assert not next(of for of in accounts if of["name"] == "Receipts")["confirmed"]

    upload(app, "bank.csv", BANK)
    read_files(app)
    booked(app)

    # The bank lists one dinner two days later: it takes one receipt, the other stays a payment of its own that waits,
    # and the bank still ends at the balance that it prints.
    assert books() == (
        {"0111": "3437.0000"},
        [("Expense - Dining", "SGD", 19, 19), ("Expense - Housing", "SGD", 44, 44)],
    )
    assert asked() == [("CORNER KIOSK", "6.5000"), ("GREENLEAF MARKET", "44.0000"), ("LANTERN NOODLE HOUSE", "19.0000")]
    assert figures(sheet_of(app), "total_assets", "net_income") == [3437, 2937]
    headers = app.get("/file-headers").json()["items"]
    assert sorted((of["account"] or "", of["institution"] or "") for of in headers) == [
        *[("", "")] * 4,
        ("0111", ""),
    ]
    # The receipt that the statement lists is of the account that paid; the others stay in `Receipts`.
    assert sorted(of["book_account"] for of in headers) == ["0111", "0111", "Receipts", "Receipts", "Receipts"]

    # A person says which account paid a later receipt that no statement lists yet.
    bank = next(of["id"] for of in app.get("/accounts").json()["items"] if of["name"] == "0111")
    photos[340] = receipt("HILL BAKERY", "2026-02-02", "10.00")
    sent = app.post("/files", files={"file": ("photo-340.png", photo(340))}, data={"account_id": bank})
    assert sent.status_code == 201, sent.text
    read_files(app)
    booked(app)
    february = report(app, "balance-sheet", as_of_date="2026-02-28")
    assert {of["name"]: of["amount"] for of in february["assets"]} == {"0111": "3427.0000"}


@pytest.mark.uc("UC-11", "UC-12")
def test_the_open_list_asks_which_account_paid_a_receipt_and_the_answer_is_taken(
    start, sign_in, work, model, read_files
):
    photos = {300: receipt("HILL BAKERY", "2026-01-09", "6.50"), 340: receipt("CORNER KIOSK", "2026-01-28", "10.00")}
    a_model_of_the_photos(model, photos)
    app = sign_in(start())
    work(**model.settings)
    upload(app, "bank.csv", BANK)
    for width in photos:
        upload(app, f"photo-{width}.png", photo(width))
    read_files(app)
    booked(app)
    files = {of["name"]: of["id"] for of in app.get("/files").json()["items"]}

    def asked() -> list[tuple]:
        found = app.get("/to-confirm").json()["items"]
        return [
            (of["kind"], of["name"], of["money_in"], of["currency"], of["amount"], of["file_id"])
            for of in found
            if of["kind"] == "receipt"
        ]

    kiosk = ("receipt", "CORNER KIOSK", False, "SGD", "10.0000", files["photo-340.png"])
    bakery = ("receipt", "HILL BAKERY", False, "SGD", "6.5000", files["photo-300.png"])
    assert asked() == [kiosk, bakery]  # the most money first
    month = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
    status = app.get("/reports/packages/status", params=month)
    assert status.status_code == 200, status.text
    assert [of["says"] for of in status.json()["open_points"] if of["kind"] == "receipt"] == [
        "Nobody has said which account paid the SGD 10.00 receipt of CORNER KIOSK.",
        "Nobody has said which account paid the SGD 6.50 receipt of HILL BAKERY.",
    ]

    # A package says the same of them, up to its last day, and is made all the same.
    def open_receipts(end: str) -> list[str]:
        found = app.get("/reports/packages/status", params={"start_date": "2026-01-01", "end_date": end})
        assert found.status_code == 200, found.text
        return [of["says"] for of in found.json()["open_points"] if of["kind"] == "receipt"]

    assert open_receipts("2026-01-31") == [
        "Nobody has said which account paid the SGD 10.00 receipt of CORNER KIOSK.",
        "Nobody has said which account paid the SGD 6.50 receipt of HILL BAKERY.",
    ]
    assert open_receipts("2026-01-15") == ["Nobody has said which account paid the SGD 6.50 receipt of HILL BAKERY."]
    made = app.post("/reports/packages", json={"start_date": "2026-01-01", "end_date": "2026-01-31"})
    assert made.status_code == 201, made.text

    bank = next(of["id"] for of in app.get("/accounts").json()["items"] if of["name"] == "0111")
    again = app.post(f"/files/{files['photo-340.png']}/reading", json={"account_id": bank})
    assert again.status_code == 202, again.text
    read_files(app)
    booked(app)
    assert asked() == [bakery]
    # The statement says all the money of January and lists no 10.00: that receipt waits, and counts nothing.
    held = {of["name"]: of["amount"] for of in sheet_of(app)["assets"]}
    assert held == {"0111": "3437.0000"}  # nor does the other, of which no account is known
    found = app.get("/to-confirm").json()["items"]
    assert [(of["name"], of["reason"], of["amount"]) for of in found if of["kind"] == "note"] == [
        ("CORNER KIOSK", "covered", "10.0000")
    ]

    # The other was paid with a card of which no file is here: the person adds it and says so.
    card = {"name": "Pocket card", "type": "liability", "currency": "SGD", "kind": "card"}
    made = app.post("/accounts", json=card)
    assert made.status_code == 201, made.text
    said = app.patch(f"/files/{files['photo-300.png']}", json={"account_id": made.json()["id"]})
    assert said.status_code == 204, said.text
    assert asked() == []
    sheet = sheet_of(app)
    assert {of["name"]: of["amount"] for of in sheet["assets"]} == {"0111": "3437.0000"}
    assert {of["name"]: of["amount"] for of in sheet["liabilities"]} == {"Pocket card": "6.5000"}
