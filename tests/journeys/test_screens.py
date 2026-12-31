"""What the screens of the redesign ask for. The exports are invented."""

from datetime import date

from test_to_confirm import FILES, a_model_of_these_files, upload_all

NOBODY = "00000000-0000-0000-0000-000000000001"


def test_periods_say_what_is_held_and_the_list_of_transactions_narrows(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    work(**model.settings)
    app = sign_in(start())
    empty = app.get("/reports/periods", params={"year": 2026}).json()
    assert (empty["state"], empty["accounts"]) == ("none", 0)
    upload_all(app, read_files, {name: FILES[name] for name in ("january.csv", "march.csv")})

    year = app.get("/reports/periods", params={"year": 2026}).json()
    assert [of["state"] for of in year["months"][:4]] == ["full", "none", "full", "none"]
    assert (year["state"], [of["state"] for of in year["quarters"]]) == ("part", ["part", "none", "none", "none"])
    (covered,) = app.get("/accounts/coverage", params={"as_of_date": date(2026, 4, 1)}).json()["items"]
    assert covered["number_ending"] == "2333"

    every = app.get("/transactions").json()
    to_look = app.get("/transactions", params={"status": "to_look"}).json()
    assert to_look["total"] == every["to_look"] and all(of["needs_look"] for of in to_look["items"])
    group = app.get("/tags").json()["items"][0]["id"]
    own = app.post("/tags", json={"name": "Trip", "parent_id": group}).json()["id"]
    assert app.get("/transactions", params={"tag_id": own}).json()["total"] == 0
    words = {"aspect": "tag", "group_id": group, "tag_ids": [own]}
    first = every["items"][0]["id"]
    assert app.post(f"/transactions/{first}/words", json=words).status_code < 300
    assert [of["id"] for of in app.get("/transactions", params={"tag_id": own}).json()["items"]] == [first]
    assert app.get("/transactions", params={"tag_id": NOBODY}).status_code == 404


def test_what_is_agreed_and_not_built_says_so(start, sign_in):
    app = sign_in(start())
    days = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
    asked = [
        app.get("/reports/position", params={"as_of_date": "2026-01-31", "compare_to": "2025-12-31"}),
        app.get("/reports/account", params=days | {"account_id": NOBODY}),
        app.get("/reports/gaps", params=days),
        app.get("/reports/income-statement/category", params=days | {"category": "GROCERIES"}),
        app.get("/reports/income-statement/exchange", params=days),
        app.get("/reports/cash-flow/bridge", params=days),
        app.get("/reports/tag", params=days | {"tag_id": NOBODY}),
        app.get("/assets"),
        app.get("/assets/item", params={"symbol": "QZX"}),
        app.post(
            "/assets/preview",
            json={
                "kind": "car",
                "name": "Invented car",
                "currency": "SGD",
                "quantity": "1",
                "price": "5",
                "day": "2026-01-05",
            },
        ),
        app.put(
            f"/trades/{NOBODY}",
            json={"day": "2026-01-05", "side": "BUY", "symbol": "QZX", "units": "1", "currency": "SGD", "price": "5"},
        ),
        app.delete("/exchange-rates", params={"currency": "USD", "day": "2026-01-05"}),
        app.get(f"/transactions/{NOBODY}/exchange"),
        app.get("/records"),
    ]
    for response in asked:
        said = (response.status_code, response.json().get("error_id"))
        assert said == (501, "not_implemented"), (response.request.url, response.text)
    back = {"start_date": "2026-02-01", "end_date": "2026-01-31"}
    assert app.get("/reports/gaps", params=back).status_code == 422
