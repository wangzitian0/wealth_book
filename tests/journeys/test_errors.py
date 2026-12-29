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
