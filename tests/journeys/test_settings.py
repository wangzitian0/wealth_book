"""What a user chose is kept."""


def test_settings_start_with_defaults_and_keep_changes(start, sign_in):
    app = sign_in(start())
    defaults = {"base_currency": "SGD", "look_budget_tokens": 150_000}
    defaults |= {"ai_classification": True, "accounting_standard": "HK", "fetch_prices": True, "default_currency": None}
    assert app.get("/settings").json() == defaults

    assert app.patch("/settings", json={"base_currency": " usd "}).json() == {**defaults, "base_currency": "USD"}
    changed = {"look_budget_tokens": 0, "ai_classification": False, "fetch_prices": False}
    chosen = {"base_currency": "USD", **changed, "accounting_standard": "HK", "default_currency": None}
    assert app.patch("/settings", json=changed).json() == chosen
    assert app.get("/settings").json() == chosen

    for bad in ({"base_currency": "XXQ"}, {"look_budget_tokens": -1}):
        refused = app.patch("/settings", json=bad)
        assert (refused.status_code, refused.json()["error_id"]) == (422, "unprocessable_entity")
    assert app.get("/settings").json() == chosen
