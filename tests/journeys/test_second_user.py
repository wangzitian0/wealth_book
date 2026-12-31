"""Another user's data is not there."""

import uuid

import pytest
from chat_client import answered, ask
from conftest import PASSWORD
from household_books import booked, report
from test_classification import judged
from test_csv import upload
from test_file_page import sheets
from test_reports import HOME, LAYOUT, SAID


@pytest.mark.uc("UC-01")
def test_a_second_user_finds_nothing_of_the_first(start, sign_in, model):
    model.turns = ["Hello."]
    owner = sign_in(start(REGISTRATION_OPEN="true", **model.settings))
    file_id = owner.post("/files", files={"file": ("statement.csv", b"date,amount\n")}).json()["id"]
    assert owner.patch("/settings", json={"base_currency": "USD"}).status_code == 200
    pictured = owner.post("/files", files={"file": ("statement.pdf", sheets("Page one"))}).json()["id"]
    package_id = owner.post("/reports/packages", json={}).json()["id"]
    session_id = answered(ask(owner, "Hello?"))
    flat = {"kind": "property_value", "name": "Harbour flat", "day": "2026-01-15", "currency": "SGD", "value": "1"}
    assert owner.put("/valuations", json=flat).status_code == 204
    typed_id = owner.get("/valuations").json()["items"][0]["id"]
    tax = {"day": "2026-01-20", "currency": "SGD", "net": "7", "tax": "3"}
    assert owner.put("/dividends", json=tax).status_code == 204
    withheld_id = owner.get("/dividends").json()["items"][0]["id"]
    trade = {"day": "2026-01-05", "side": "BUY", "symbol": "QZX", "units": "1", "price": "10", "currency": "SGD"}
    trade_id = owner.post("/trades", json=trade).json()["id"]
    api_key_id = owner.post("/auth/api-keys", json={"name": "Owner key", "password": PASSWORD}).json()["id"]
    watches = {"name": "Watches", "unit": "piece", "price_source": "typed"}
    kind_id = owner.post("/asset-kinds", json=watches).json()["id"]
    gone_id = owner.post("/files", files={"file": ("gone.csv", b"date,amount\n\n")}).json()["id"]
    assert owner.delete(f"/files/{gone_id}").status_code == 204
    node_id = owner.post("/category-nodes", json={"parent": "GROCERIES", "name": "Hidden shelf"}).json()["ref"]

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.get("/files").json() == {"items": []}
    assert other.get("/settings").json()["base_currency"] == "SGD"
    assert other.get("/reports/packages").json() == {"items": []}
    assert other.get("/chat/sessions").json() == {"items": []}
    assert other.get("/records").json() == {"items": []}
    assert other.get("/valuations").json()["items"] == other.get("/dividends").json()["items"] == []
    assert other.get("/trades").json() == {"items": [], "open": [], "lots": [], "sold": [], "accounts": []}
    assert other.get("/auth/api-keys").json() == []
    assert other.get("/reports/balance-sheet", params={"as_of_date": "2026-01-31"}).json()["assets"] == []

    # Every route that takes an id. A new one fails here until it is checked too.
    by_id = {path for path in other.get("/openapi.json").json()["paths"] if "{" in path}
    only_changes = {"/files/{file_id}/reading", "/files/{file_id}/password"}
    only_changes |= {"/transactions/{transaction_id}/words", "/transactions/{transaction_id}/undo"}
    only_changes |= {"/tags/{tag_id}", "/accounts/{account_id}/merge", "/accounts/{account_id}/unmerge"}
    only_changes |= {"/chat/messages/{message_id}/proposals/{number}"}
    only_changes |= {"/files/{file_id}/restore", "/transactions/{transaction_id}/photos"}
    only_changes |= {"/trades/{trade_id}/payment"}
    # Asked below, on a transaction of the owner's.
    only_changes |= {"/transactions/{transaction_id}/exchange", "/transactions/{transaction_id}/refunds"}
    # These two need rows and a judging: the next journey asks them.
    only_changes |= {"/payee-rules/{rule_id}", "/tags/judged/{run_id}/undo"}
    only_changes |= {"/accounts/{account_id}/omitted", "/accounts/{account_id}/filing"}
    of_packages = {"/reports/packages/{package_id}", "/reports/packages/{package_id}/export"}
    typed = {"/journal-entries/{entry_id}/void", "/accounts/{account_id}"}
    typed |= {"/journal-entries/{entry_id}", "/journal-entries/{entry_id}/post", "/noted-totals/{total_id}"}
    typed |= {"/journal-entries/{entry_id}/restore", "/assets/{account_id}/records"}
    of_photo = {"/transactions/{transaction_id}/photos/{photo_id}"}
    of_page = {"/files/{file_id}/pages/{page}"}
    of_reading = {"/files/{file_id}/readings", "/files/{file_id}/pages"}
    of_chat = {"/chat/sessions/{session_id}"}
    taken_back = {"/valuations/{valuation_id}": typed_id, "/dividends/{record_id}": withheld_id}
    taken_back["/trades/{trade_id}"] = trade_id
    taken_back["/auth/api-keys/{key_id}"] = api_key_id
    taken_back["/category-nodes/{node_id}"] = node_id
    taken_back["/asset-kinds/{kind_id}"] = kind_id
    of_every = {"/files/{file_id}", "/files/{file_id}/content"} | only_changes | of_packages | typed | of_chat
    of_every |= of_page | of_reading | of_photo
    of_every.add("/transactions/{transaction_id}")
    assert by_id == of_every | taken_back.keys()
    for path, record in taken_back.items():
        theirs, nobodys = (other.delete(path.rsplit("/", 1)[0] + f"/{of}") for of in (record, uuid.uuid4()))
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), path
        assert theirs.json()["detail"] == nobodys.json()["detail"]
    assert len(owner.get("/valuations").json()["items"]) == len(owner.get("/dividends").json()["items"]) == 1
    assert len(owner.get("/trades").json()["items"]) == 1
    assert len(owner.get("/auth/api-keys").json()) == 1
    assert [of["id"] for of in owner.get("/asset-kinds").json()["items"]] == [kind_id]
    assert other.get("/asset-kinds").json() == {"items": []}
    of_theirs = {"kind": "other", "custom_kind_id": kind_id, "name": "Dial", "currency": "SGD"}
    of_theirs |= {"quantity": "1", "price": "1", "day": "2026-01-05"}
    assert other.post("/assets", json=of_theirs).status_code == 404
    assert "Hidden shelf" in owner.get("/categories").text and "Hidden shelf" not in other.get("/categories").text
    # Nor is a node of theirs one to put a node under.
    assert other.post("/category-nodes", json={"parent": node_id, "name": "Under theirs"}).status_code == 404
    # Another user's security is nobody's: the method of their trades stays.
    assert other.put("/trades/method", json={"symbol": "QZX", "method": "LIFO"}).status_code == 404
    assert owner.get("/trades").json()["items"][0]["method"] == "FIFO"
    # What a person answers to a proposal of the chat is theirs alone.
    said = owner.get(f"/chat/sessions/{session_id}").json()["items"][-1]["id"]
    theirs, nobodys = (
        other.post(f"/chat/messages/{of}/proposals/0", json={"answer": "done"}) for of in (said, uuid.uuid4())
    )
    assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found")
    assert theirs.json()["detail"] == nobodys.json()["detail"]
    # What was deleted is as little theirs: not listed, not restored, not purged.
    assert other.get("/files", params={"deleted": True}).json() == {"items": []}
    for method, path in (("POST", "/files/{}/restore"), ("DELETE", "/files/{}?purge=true")):
        theirs, nobodys = (other.request(method, path.format(of)) for of in (gone_id, uuid.uuid4()))
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), (method, path)
        assert theirs.json()["detail"] == nobodys.json()["detail"]
    assert [of["id"] for of in owner.get("/files", params={"deleted": True}).json()["items"]] == [gone_id]
    # What changes a file answers a stranger as it answers for a file that nobody has.
    for method, path, body in (
        ("DELETE", "/files/{file_id}", None),
        ("PATCH", "/files/{file_id}", {"note": "not theirs"}),
        ("POST", "/files/{file_id}/reading", None),
        ("POST", "/files/{file_id}/password", {"password": "not theirs"}),
        ("DELETE", "/files/{file_id}?purge=true", None),
        ("DELETE", "/chat/sessions/{session_id}", None),
    ):
        theirs = other.request(method, path.format(file_id=file_id, session_id=session_id), json=body)
        nobodys = other.request(method, path.format(file_id=uuid.uuid4(), session_id=uuid.uuid4()), json=body)
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), (method, path)
        assert theirs.json()["detail"] == nobodys.json()["detail"]
    mine = {"type": "asset", "currency": "USD"}
    first, second = (owner.post("/accounts", json=mine | {"name": name}).json()["id"] for name in ("Jar", "Tin"))
    lines = [{"account_id": of, "direction": way, "amount": "1"} for of, way in ((first, "debit"), (second, "credit"))]
    entry = owner.post("/journal-entries", json={"day": "2026-01-05", "memo": "Coin", "lines": lines})
    assert entry.status_code == 201, entry.text
    draft = owner.post("/journal-entries", json={"day": "2026-01-06", "memo": "Later", "lines": lines, "draft": True})
    assert draft.status_code == 201, draft.text
    noted = owner.post("/noted-totals", json={"account_id": first, "first_month": "2026-01", "change": "-5"})
    assert noted.status_code == 201, noted.text
    assert other.get("/noted-totals").json() == {"items": []}
    of_theirs = {"account_id": first, "first_month": "2026-01", "change": "-5"}
    assert other.post("/noted-totals", json=of_theirs).status_code == 404
    # Nobody else's transaction can be spoken of.
    of_owner = owner.get("/transactions").json()["items"]
    nothing = {"items": [], "total": 0, "to_look": 0, "currency": "SGD", "amount": "0", "groups": []}
    assert of_owner and other.get("/transactions").json() == nothing
    own_group = other.get("/tags").json()["items"][0]["id"]  # a label of one's own does not open theirs
    for method, path, body in (
        ("GET", "/transactions/{id}", None),
        ("GET", "/transactions/{id}/exchange", None),
        ("GET", "/transactions/{id}/refunds", None),
        ("PUT", "/transactions/{id}/refunds", {"purchase_id": None}),
        ("POST", "/transactions/{id}/words", {"aspect": "tag", "group_id": own_group, "tag_ids": []}),
        ("POST", "/transactions/{id}/words", {"aspect": "void"}),
        ("POST", "/transactions/{id}/undo", {"act": str(uuid.uuid4())}),
    ):
        theirs = other.request(method, path.format(id=of_owner[0]["id"]), json=body)
        nobodys = other.request(method, path.format(id=uuid.uuid4()), json=body)
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), (method, path)
        assert theirs.json()["detail"] == nobodys.json()["detail"]
    # Nor a label of theirs: not renamed, not removed, not put on a transaction of one's own.
    project = next(of["id"] for of in owner.get("/tags").json()["items"] if of["name"] == "Projects")
    hidden = owner.post("/tags", json={"name": "Hidden label", "parent_id": project}).json()["id"]
    assert "Hidden label" not in other.get("/tags").text
    for method, body in (("PATCH", {"name": "not theirs"}), ("DELETE", None)):
        theirs = other.request(method, f"/tags/{hidden}", json=body)
        nobodys = other.request(method, f"/tags/{uuid.uuid4()}", json=body)
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), method
        assert theirs.json()["detail"] == nobodys.json()["detail"]
    assert other.post("/tags", json={"name": "Under theirs", "parent_id": hidden}).status_code == 404
    for method, path, body, of in (
        ("POST", "/journal-entries/{entry_id}/void", {"reason": "not theirs"}, entry.json()["id"]),
        ("POST", "/journal-entries/{entry_id}/post", None, draft.json()["id"]),
        ("DELETE", "/journal-entries/{entry_id}", None, draft.json()["id"]),
        ("PATCH", "/accounts/{account_id}", {"name": "not theirs"}, first),
        ("DELETE", "/accounts/{account_id}", None, first),
        ("POST", "/accounts/{account_id}/merge", {"into_id": second}, first),
        ("POST", "/accounts/{account_id}/unmerge", None, first),
        ("POST", "/accounts/{account_id}/omitted", {"answer": "closed"}, first),
        ("POST", "/accounts/{account_id}/filing", {"name": "Jar", "answer": "apart"}, first),
        ("DELETE", "/noted-totals/{total_id}", None, noted.json()["id"]),
        ("POST", "/journal-entries/{entry_id}/restore", None, entry.json()["id"]),
        ("POST", "/assets/{account_id}/records", {"side": "BUY", "day": "2026-01-05", "quantity": "1"}, first),
    ):
        theirs = other.request(method, path.format(entry_id=of, account_id=of, total_id=of), json=body)
        anyones = {key: uuid.uuid4() for key in ("entry_id", "account_id", "total_id")}
        nobodys = other.request(method, path.format(**anyones), json=body)
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), (method, path)
        assert theirs.json()["detail"] == nobodys.json()["detail"]
    assert other.get("/accounts").json() == other.get("/journal-entries").json() == {"items": []}
    # An account of theirs cannot hold one of the first user's, and no line of theirs is on one.
    assert other.post("/accounts", json=mine | {"name": "Box", "parent_id": first}).status_code == 404
    # Nor can a trade be said to be of it.
    theirs = {"day": "2026-01-05", "side": "SELL", "symbol": "QZX", "units": "1", "price": "10", "currency": "SGD"}
    assert other.post("/trades", json=theirs | {"account_id": first}).status_code == 422
    assert other.post("/trades", json=theirs | {"cash_account_id": first}).status_code == 422
    # Nor can anything be said of the payment of a trade of the first user, or of a trade with a movement of theirs.
    own_trade = other.post("/trades", json=theirs).json()["id"]
    for trade, movement in ((trade_id, uuid.uuid4()), (own_trade, entry.json()["id"])):
        said = {"entry_id": str(movement), "same": True}
        refused = other.post(f"/trades/{trade}/payment", json=said)
        assert (refused.status_code, refused.json()["error_id"]) == (404, "not_found")
    assert other.post("/journal-entries", json={"day": "2026-01-05", "memo": "Coin", "lines": lines}).status_code == 404
    # Nor is it looked at what a note on it would do; and no row and no price of theirs is listed.
    tried = other.post("/journal-entries/preview", json={"day": "2026-01-05", "lines": lines})
    assert (tried.status_code, tried.json()["error_id"]) == (404, "not_found")
    assert other.get("/book-rows").json() == other.get("/prices", params={"symbol": "QZX"}).json() == {"items": []}
    assert (
        other.put("/accounts/opening-balances", json={"day": "2026-01-01", "balances": {first: "5"}}).status_code == 404
    )
    # The third is the books' own: the other side of what the noted total says and no entry does.
    names = [of["name"] for of in owner.get("/accounts").json()["items"]]
    assert names == ["Jar", "Tin", "Unexplained, no file covers these days"]
    memos = [of["memo"] for of in owner.get("/journal-entries").json()["items"]]
    assert memos == ["Coin", "A total that you noted, not all of it recorded"]
    drafts = owner.get("/journal-entries", params={"status": "draft"}).json()["items"]
    assert [(of["memo"], of["draft"]) for of in drafts] == [("Later", True)]
    assert len(owner.get("/noted-totals").json()["items"]) == 1
    # A photo is shown to its owner alone, and nobody else can add one.
    photos = f"/transactions/{entry.json()['id']}/photos"
    picture = {"file": ("till.png", b"\x89PNG\r\n\x1a\n", "image/png")}
    assert owner.post(photos, files=picture).status_code == 204
    (kept,) = owner.get(f"/transactions/{entry.json()['id']}").json()["remarks"]
    for method, path, sent in (
        ("POST", "/transactions/{}/photos", picture),
        ("GET", "/transactions/{}/photos/{}", None),
    ):
        theirs, nobodys = (
            other.request(method, path.format(of, kept["photo_id"]), files=sent)
            for of in (entry.json()["id"], uuid.uuid4())
        )
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), (method, path)
        assert theirs.json()["detail"] == nobodys.json()["detail"]
    assert owner.get(f"{photos}/{kept['photo_id']}").status_code == 200
    for path in by_id - only_changes - typed - of_page - of_photo - taken_back.keys():
        of_owner = {"file_id": file_id, "package_id": package_id, "session_id": session_id}
        of_owner["transaction_id"] = entry.json()["id"]
        owned = path.format(**of_owner)
        assert owner.get(owned).status_code == 200
        theirs = other.get(owned)
        nobodys = other.get(path.format(**{key: uuid.uuid4() for key in of_owner}))
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), path
        assert theirs.json()["detail"] == nobodys.json()["detail"]

    # A page is a picture of the file: the owner sees it, and a stranger is told what is told of a file that nobody has.
    assert owner.get(f"/files/{pictured}/pages/1").status_code == 200
    theirs, nobodys = (other.get(f"/files/{of}/pages/1") for of in (pictured, uuid.uuid4()))
    assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found")
    assert theirs.json()["detail"] == nobodys.json()["detail"]

    # The same bytes are one file per user, not one in the whole app.
    assert other.post("/files", files={"file": ("statement.csv", b"date,amount\n")}).status_code == 201


@pytest.mark.uc("UC-01")
def test_a_second_user_cannot_trace_a_figure_of_the_first(start, sign_in, work, model, read_files):
    model.judges = lambda payers: [{"index": of["index"], "category": SAID[of["text"]], "why": "x"} for of in payers]
    model.says("Home account of", LAYOUT | {"currency": "SGD"})
    owner = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    upload(owner, "home.csv", HOME)
    read_files(owner)
    booked(owner)
    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")

    # The routes that take an id of a line of a report.
    days = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
    sheet = report(owner, "balance-sheet", as_of_date=days["end_date"])
    fees = report(owner, "income-statement", **days)["expenses"][0]
    paid = report(owner, "cash-flow", **days)["lines"][0]
    for name, params in (
        ("balance-sheet", {"as_of_date": days["end_date"], "account_id": sheet["assets"][0]["account_id"]}),
        ("income-statement", {**days, "account_id": fees["account_id"]}),
        ("cash-flow", {**days, "line_id": paid["line_id"]}),
    ):
        path = f"/reports/{name}/entries"
        assert owner.get(path, params={"currency": "SGD", **params}).json()["items"], path
        theirs = other.get(path, params={"currency": "SGD", **params})
        nobodys = other.get(path, params={"currency": "SGD", **params, "account_id": uuid.uuid4(), "line_id": "x"})
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), path
        assert theirs.json()["detail"] == nobodys.json()["detail"]
    assert other.get("/reports/coverage", params={"as_of_date": days["end_date"]}).json() == {"first_day": None}
    # The overview takes no id: the other one reads empty statements where the owner reads figures.
    mine, theirs = (of.get("/reports/overview", params=days).json() for of in (owner, other))
    assert mine["balance_sheet"]["assets"] and mine["change_since"]
    assert theirs["change_since"] is None
    for statement, part in (("balance_sheet", "assets"), ("income_statement", "expenses"), ("cash_flow", "lines")):
        assert theirs[statement][part] == [], statement

    # What a person said of a payee and what the model judged are the owner's alone.
    model.labels = lambda labels, payers: [{"index": of["index"], "label": 1} for of in payers]
    project = next(of["id"] for of in owner.get("/tags").json()["items"] if of["name"] == "Projects")
    assert owner.post("/tags", json={"name": "Trip", "parent_id": project}).status_code == 201
    (run,) = judged(owner)
    word = {"row_id": owner.get("/payers").json()["items"][0]["row_id"], "category": "DINING", "for_payer": True}
    assert owner.put("/judgements", json={"items": [word]}).status_code == 204
    (rule,) = owner.get("/payee-rules").json()["items"]
    assert other.get("/payee-rules").json() == {"items": []}
    assert other.get("/tags").json()["judged"] == []
    for method, path, record in (
        ("DELETE", "/payee-rules/{}", rule["id"]),
        ("POST", "/tags/judged/{}/undo", run["id"]),
    ):
        theirs, nobodys = (other.request(method, path.format(of)) for of in (record, uuid.uuid4()))
        assert (theirs.status_code, theirs.json()["error_id"]) == (404, "not_found"), (method, path)
        assert theirs.json()["detail"] == nobodys.json()["detail"]
    assert len(owner.get("/payee-rules").json()["items"]) == len(judged(owner)) == 1
