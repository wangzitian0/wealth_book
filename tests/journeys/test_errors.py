"""An input error says where and why, and repeats nothing that was sent."""

from conftest import PASSWORD

SENT = "sentinel-7f3a9c"


def test_validation_errors_do_not_echo_the_request(start, sign_in):
    app = sign_in(start())
    json_type = {"Content-Type": "application/json"}
    refused = [
        app.post("/auth/register", json={"email": SENT, "password": PASSWORD}),
        app.post("/auth/register", json={"email": "owner@example.com", "password": SENT[:7]}),
        app.post("/auth/register", json={"email": "owner@example.com", "password": SENT * 5}),  # over 72 bytes
        app.post("/auth/register", json={"email": "owner@example.com", "password": PASSWORD, "name": [SENT]}),
        app.post("/auth/login", json={"email": "owner@example.com", "password": SENT * 5}),
        app.post("/auth/login", content=f'{{"email": {SENT}', headers=json_type),
        app.patch("/settings", json={"look_budget_tokens": SENT}),
        app.post("/files", data={"file": SENT}),
        app.get("/files", params={"limit": SENT}),
    ]
    for response in refused:
        assert response.status_code == 422, response.text
        body = response.json()
        assert set(body) == {"error_id", "detail", "request_id"}
        assert body["error_id"] == "unprocessable_entity"
        assert [set(item) for item in body["detail"]] == [{"loc", "msg", "type"}] * len(body["detail"])
        assert SENT[:7] not in response.text, response.text

    missing = app.get("/nowhere")
    assert missing.json() == {
        "error_id": "not_found",
        "detail": "Not Found",
        "request_id": missing.headers["x-request-id"],
    }
    assert app.get("/auth/me", headers={"X-Request-ID": "trace-me-1"}).headers["x-request-id"] == "trace-me-1"


def test_a_period_that_starts_after_it_ends_is_refused_by_every_report(start, sign_in):
    app = sign_in(start())
    days = {"start_date": "2026-02-01", "end_date": "2026-01-31"}
    account = "00000000-0000-0000-0000-000000000001"
    asked = {
        "overview": {},
        "income-statement": {},
        "cash-flow": {},
        "performance": {},
        "income-statement/entries": {"account_id": account, "currency": "SGD"},
        "cash-flow/entries": {"line_id": "net"},
    }
    for path, more in asked.items():
        refused = app.get(f"/reports/{path}", params=days | more)
        assert (refused.status_code, refused.json()["detail"]) == (422, "The period starts after it ends"), path


def test_what_is_refused_is_said_without_the_names_inside_the_app(start, sign_in):
    app = sign_in(start())
    nowhere = "00000000-0000-0000-0000-000000000001"

    def said(response) -> tuple[int, object]:
        return response.status_code, response.json()["detail"]

    no_currency = (422, "That is not a currency code.")
    assert said(app.patch("/settings", json={"base_currency": "xxq"})) == no_currency
    rate = {"currency": "xxq", "day": "2026-01-01", "rate": "2"}
    assert said(app.put("/exchange-rates", json=rate)) == no_currency
    price = {"symbol": "QZX", "day": "2026-01-01", "currency": "xxq", "price": "2"}
    assert said(app.put("/prices", json=price)) == no_currency

    for path in (f"/reports/packages/{nowhere}", f"/files/{nowhere}"):
        assert said(app.get(path))[0] == 404
    for gone in (f"/trades/{nowhere}", f"/valuations/{nowhere}", f"/dividends/{nowhere}"):
        assert said(app.delete(gone)) == (404, "There is nothing of yours with this id"), gone

    # An address that holds no id is one at which there is nothing.
    for path in ("/files/garbage", "/reports/packages/garbage"):
        status, detail = said(app.get(path))
        assert (status, [of["msg"] for of in detail]) == (422, ["There is nothing at this address"]), path
    status, detail = said(app.get("/source-rows", params={"file_id": "garbage"}))
    assert (status, [of["msg"] for of in detail]) == (422, ["This is not an id"])
