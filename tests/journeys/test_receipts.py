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

    # Alone they are booked, and the account that paid is not known.
    assert books() == (
        {"Receipts": "-88.5000"},
        [("Expense - Dining", "SGD", 38, 38), ("Expense - Groceries", "SGD", 50.5, 50.5)],
    )
    assert not next(of for of in sheet_of(app)["assets"] if of["name"] == "Receipts")["confirmed"]

    upload(app, "bank.csv", BANK)
    read_files(app)
    booked(app)

    # The bank lists one dinner two days later: it takes one receipt, the other stays a payment of its own, and the
    # bank still ends at the balance that it prints.
    assert books() == (
        {"0111": "3437.0000", "Receipts": "-69.5000"},
        [
            ("Expense - Dining", "SGD", 38, 38),
            ("Expense - Groceries", "SGD", 50.5, 50.5),
            ("Expense - Housing", "SGD", 44, 44),
        ],
    )
    assert figures(sheet_of(app), "total_assets", "net_income") == [3367.5, 2867.5]
    headers = app.get("/file-headers").json()["items"]
    assert sorted((of["account"] or "", of["institution"] or "") for of in headers) == [
        *[("", "")] * 4,
        ("0111", ""),
    ]

    # A person says which account paid a later receipt that no statement lists yet.
    bank = next(of["id"] for of in app.get("/accounts").json()["items"] if of["name"] == "0111")
    photos[340] = receipt("HILL BAKERY", "2026-02-02", "10.00")
    sent = app.post("/files", files={"file": ("photo-340.png", photo(340))}, data={"account_id": bank})
    assert sent.status_code == 201, sent.text
    read_files(app)
    booked(app)
    february = report(app, "balance-sheet", as_of_date="2026-02-28")
    assert {of["name"]: of["amount"] for of in february["assets"]} == {"0111": "3427.0000", "Receipts": "-69.5000"}
