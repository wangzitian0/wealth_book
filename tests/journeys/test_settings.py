"""What a user chose is kept."""


def test_settings_start_with_defaults_and_keep_changes(start, sign_in):
    app = sign_in(start())
    defaults = {"base_currency": "SGD", "reporting_standard": None, "look_budget_tokens": 150_000}
    defaults["ai_classification"] = True
    assert app.get("/settings").json() == defaults

    assert app.patch("/settings", json={"base_currency": " usd "}).json() == {**defaults, "base_currency": "USD"}
    changed = {"reporting_standard": "personal_hkfrs_like", "look_budget_tokens": 0, "ai_classification": False}
    chosen = {"base_currency": "USD", **changed}
    assert app.patch("/settings", json=changed).json() == chosen
    assert app.get("/settings").json() == chosen

    for bad in ({"base_currency": "XXQ"}, {"look_budget_tokens": -1}):
        refused = app.patch("/settings", json={"reporting_standard": "other", **bad})
        assert (refused.status_code, refused.json()["error_id"]) == (422, "unprocessable_entity")
    assert app.get("/settings").json() == chosen
