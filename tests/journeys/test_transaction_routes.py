"""One transaction more closely, and everything that was put in. The statements are invented; every figure is their
arithmetic."""

from decimal import Decimal

from test_csv import upload
from test_file_page import judged_as
from test_foreign_money import DOLLARS, close
from test_to_confirm import LAYOUT, export, upload_all
from test_transactions import ids_by_memo, transaction

NOBODY = "00000000-0000-0000-0000-000000000001"
SHOP = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "500.00", "480.00",
    "2026-01-09,NORTH WARDROBE,-80.00",
    "2026-01-12,XK 4471,-20.00",
    "2026-01-20,WARDROBE BACK,80.00",
)  # fmt: skip
SAID = {"NORTH WARDROBE": "SHOPPING", "XK 4471": "TO_CONFIRM", "WARDROBE BACK": "TO_CONFIRM"}


def shop(start, sign_in, work, model, read_files):
    model.says("Everyday account of", LAYOUT)
    model.judges = judged_as(SAID)
    app = sign_in(start())
    work(**model.settings)
    file = upload_all(app, read_files, {"january.csv": SHOP})["january.csv"]
    return app, file, ids_by_memo(app)


def found(app, path: str, **params) -> dict:
    answer = app.get(path, params=params)
    assert answer.status_code == 200, answer.text
    return answer.json()


def on_node(app, node: str) -> set[str]:
    return {of["memo"] for of in found(app, "/transactions", node=node)["items"]}


def test_a_side_of_the_category_tree_has_what_is_to_confirm(start, sign_in, work, model, read_files):
    app, _, _ = shop(start, sign_in, work, model, read_files)
    assert on_node(app, "expense") == {"NORTH WARDROBE", "XK 4471"}
    assert on_node(app, "income") == {"WARDROBE BACK"}
    # No category names them: only their side has them.
    assert on_node(app, "expense.operating") == {"NORTH WARDROBE"}
    assert on_node(app, "income.other") == set()


def test_a_refund_is_linked_to_its_purchase_booked_as_it_and_taken_back(start, sign_in, work, model, read_files):
    app, file, ids = shop(start, sign_in, work, model, read_files)
    bought, back = ids["NORTH WARDROBE"], ids["WARDROBE BACK"]
    path = f"/transactions/{back}/refunds"
    nothing = {"refund_of": None, "refunded_by": []}
    assert found(app, path) == nothing

    spent = f"/transactions/{ids['XK 4471']}/refunds"
    for wrong, body in ((path, back), (spent, bought), (f"/transactions/{bought}/refunds", back)):
        assert app.put(wrong, json={"purchase_id": body}).status_code == 422, wrong
    assert app.put(path, json={"purchase_id": NOBODY}).status_code == 404
    assert app.put(path, json={"purchase_id": bought}).status_code == 204

    of_it = found(app, path)["refund_of"]
    assert (of_it["transaction_id"], of_it["day"], Decimal(of_it["amount"]), of_it["currency"]) == (
        bought,
        "2026-01-09",
        80,
        "SGD",
    )
    (by,) = found(app, f"/transactions/{bought}/refunds")["refunded_by"]
    assert (by["transaction_id"], by["day"], Decimal(by["amount"])) == (back, "2026-01-20", 80)
    # The money that came back lowers the spending that it gives back, on its own day.
    listed = found(app, "/transactions", group_by="category")
    assert {of["key"]: Decimal(of["amount"]) for of in listed["groups"]} == {"SHOPPING": 0, "TO_CONFIRM": -20}

    # A word of the person holds when the file is taken away and comes back.
    assert app.delete(f"/files/{file['id']}").status_code == 204
    assert app.post(f"/files/{file['id']}/restore").status_code == 204
    assert found(app, path)["refund_of"]["transaction_id"] == bought

    # Said to be of no purchase: the link goes, and the category that came with it.
    assert app.put(path, json={"purchase_id": None}).status_code == 204
    assert found(app, path) == nothing and found(app, f"/transactions/{bought}/refunds") == nothing
    assert on_node(app, "income") == {"WARDROBE BACK"}

    # It is also taken back as any change of a transaction is.
    assert app.put(path, json={"purchase_id": bought}).status_code == 204
    act = [of for of in transaction(app, back)["changes"] if not of["undone"]][-1]["id"]
    assert app.post(f"/transactions/{back}/undo", json={"act": act}).status_code == 204
    assert found(app, path) == nothing and on_node(app, "income") == {"WARDROBE BACK"}


def test_an_exchange_says_both_sides_the_rate_of_the_deal_and_that_of_its_day(start, sign_in, work, model, read_files):
    model.says("Dollar account of", DOLLARS)
    model.says("Home account of", LAYOUT)
    model.judges = judged_as({"TRANSFER TO HOME": "TRANSFER", "TRANSFER FROM DOLLARS": "TRANSFER", "XK 4471": "DINING"})
    app = sign_in(start())
    work(**model.settings)
    close(app, "USD", "2026-01-29", "1.35")
    close(app, "USD", "2026-01-30", "1.4")
    days = ("2026-01-01", "2026-01-31")
    sent = export("Dollar account of", "777-888-999", *days, "500.00", "400.00", "2026-01-30,TRANSFER TO HOME,-100.00")
    got = export(
        "Home account of", "444-555-666", *days, "200.00", "316.00",
        "2026-01-30,TRANSFER FROM DOLLARS,136.00",
        "2026-01-30,XK 4471,-20.00",
    )  # fmt: skip
    upload_all(app, read_files, {"dollars.csv": sent, "home.csv": got})
    ids = ids_by_memo(app)

    card = found(app, f"/transactions/{ids['TRANSFER TO HOME']}/exchange")
    assert (card["currency"], card["rate_of"], card["rate_in"], card["rate_day"]) == ("SGD", "USD", "SGD", "2026-01-29")
    assert (card["sold"]["currency"], Decimal(card["sold"]["amount"])) == ("USD", 100)
    assert (card["bought"]["currency"], Decimal(card["bought"]["amount"])) == ("SGD", 136)
    assert [Decimal(card[name]) for name in ("deal_rate", "day_rate", "difference")] == [
        Decimal("1.36"),
        Decimal("1.35"),
        1,
    ]
    assert app.get(f"/transactions/{ids['XK 4471']}/exchange").status_code == 404
    assert app.get(f"/transactions/{NOBODY}/exchange").status_code == 404


def test_every_record_is_listed_with_where_it_stands(start, sign_in, work, model, read_files):
    app, _, _ = shop(start, sign_in, work, model, read_files)
    upload(app, "broken.pdf", b"%PDF-1.4 and nothing more")
    read_files(app)
    accounts = found(app, "/accounts")["items"]
    (bank,) = [of["id"] for of in accounts if of["name"].endswith("2333")]

    def note(day: str, memo: str, amount: str, **more) -> str:
        lines = [
            {"account_id": bank, "direction": "credit", "amount": amount},
            {"direction": "debit", "amount": amount},
        ]
        kept = app.post("/journal-entries", json={"day": day, "memo": memo, "lines": lines} | more)
        assert kept.status_code == 201, kept.text
        return kept.json()["id"]

    note("2026-01-15", "Kite", "7.00")  # the statement of that day does not list it: it waits
    note("2026-02-03", "Lamp", "9.00")  # no statement of that day: it counts
    gone = note("2026-02-04", "Vase", "4.00")
    assert app.post(f"/journal-entries/{gone}/void", json={"reason": "Typed twice"}).status_code == 204
    note("2026-02-05", "Rug", "5.00", draft=True)
    car = {"kind": "car", "name": "Invented car", "currency": "SGD", "quantity": "1", "price": "5", "day": "2026-03-01"}
    assert app.post("/assets", json=car).status_code == 201
    trade = {"day": "2026-02-10", "side": "BUY", "symbol": "QZX", "units": "1", "price": "10", "currency": "SGD"}
    assert app.post("/trades", json=trade | {"cash_account_id": bank}).status_code == 201
    flat = {"kind": "property_value", "name": "Harbour flat", "day": "2026-02-11", "currency": "SGD", "value": "1"}
    assert app.put("/valuations", json=flat).status_code == 204
    close(app, "USD", "2026-02-12", "1.3")

    listed = found(app, "/records")["items"]
    of_title = {of["title"]: (of["kind"], of["status"], of["state"]) for of in listed}
    assert of_title == {
        "january.csv": ("file", "done", "done"),
        "broken.pdf": ("file", "fail", "to_do"),
        "Kite": ("note", "waiting", "to_do"),
        "Lamp": ("note", "recorded", "done"),
        "Vase": ("note", "voided", "done"),
        "Rug": ("note", "draft", "to_do"),
        "Added 1 Invented car": ("asset", "recorded", "done"),
        "QZX": ("trade", "recorded", "done"),
        "Harbour flat": ("price", "recorded", "done"),
        "USD": ("price", "recorded", "done"),
    }
    one = {of["title"]: of for of in listed}
    statement = one["january.csv"]
    assert (statement["rows"], statement["first_day"], statement["last_day"]) == (3, "2026-01-01", "2026-01-31")
    assert statement["accounts"] and one["broken.pdf"]["reason"] and one["Vase"]["reason"] == "Typed twice"
    assert one["Lamp"]["added_at"] and one["QZX"]["added_at"] and one["Rug"]["added_at"] is None
    assert [of["title"] for of in listed][:2] == ["broken.pdf", "Added 1 Invented car"]  # the latest days first
    assert {of["title"] for of in found(app, "/records", state="to_do")["items"]} == {"broken.pdf", "Kite", "Rug"}
    added = [of["added_at"] for of in found(app, "/records", order="added")["items"]]
    assert added == sorted(added, key=lambda at: at or "", reverse=True)
