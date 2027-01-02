"""The chat over the books of the invented household. The stand-in model calls the tools that the test names, so what
is asserted is what the app then gave it: the figures of the files that this user uploaded, and nothing of another's."""

import json
import uuid
from datetime import date
from decimal import Decimal

import pytest
from chat_client import answered, ask, said, tool_results
from conftest import Breaks
from household_books import (
    CSV_FILES,
    CSV_STATEMENTS,
    LEDGER,
    a_model_of_the_books,
    booked,
    books_without_ids,
    report,
)
from test_csv import upload
from test_holdings import EXPORT, MARCH_FIRST, MARCH_SECOND, state

PERIOD = {"start_date": "2026-01-01", "end_date": "2026-03-31"}
AS_OF = {"as_of_date": "2026-03-31"}
# Every tool, with nothing that narrows what it finds.
EVERYTHING = [
    ("get_balance_sheet", AS_OF),
    ("get_income_statement", PERIOD),
    ("get_cash_flow", PERIOD),
    ("get_holdings", AS_OF),
    ("get_statements_overview", {}),
    ("get_open_points", {}),
    ("get_accounts", AS_OF),
    ("search_transactions", {}),
    ("get_payer_history", {}),
]
DISCLAIMER = "The above analysis is for reference only."
DAYS = "Jan 1, 2026 to Mar 31, 2026"
# Where an answer that every tool was read for leads: each page once, over the days that were read.
BEHIND = [
    ("Balance sheet, Mar 31, 2026", "/balance-sheet?start=2026-03-01&end=2026-03-31"),
    (f"Income statement, {DAYS}", "/income-statement?start=2026-01-01&end=2026-03-31"),
    (f"Cash flow, {DAYS}", "/cash-flow?start=2026-01-01&end=2026-03-31"),
    ("Holdings, Mar 31, 2026", "/portfolio?start=2026-03-01&end=2026-03-31"),
    ("Files", "/files"),
    ("Accounts", "/accounts"),
    ("Audit", "/transactions"),
]


def links_of_the_last(app, session: str) -> list:
    return [(of["label"], of["href"]) for of in app.get(f"/chat/sessions/{session}").json()["items"][-1]["links"]]


# What the exports of the household list: each movement once, however many of them list it.
LISTED = {row: text for statement in CSV_STATEMENTS for row, text in LEDGER.listed(statement)}


def paid_for(category: str) -> list:
    return [row for row in LISTED if row.category == category]


def money(rows) -> Decimal:
    return sum((abs(row.amount) for row in rows), Decimal(0))


@pytest.mark.uc("UC-50")
def test_the_chat_answers_from_the_files_of_who_asks_and_of_nobody_else(start, sign_in, work, model, read_files):
    a_model_of_the_books(model)
    owner = sign_in(start(REGISTRATION_OPEN="true", **model.settings))
    work(**model.settings)
    for name, content in CSV_FILES.items():
        upload(owner, name, content)
    read_files(owner)
    booked(owner)
    before = books_without_ids(owner)

    model.turns = [EVERYTHING, "You paid SGD 130.20 for groceries."]
    events = ask(owner, "What did I spend on groceries?")
    session = answered(events)
    assert said(events) == f"You paid SGD 130.20 for groceries.\n\n{DISCLAIMER}"

    first, second = model.chats
    system, question = first["messages"]
    assert question == {"role": "user", "content": "What did I spend on groceries?"}
    assert f"Today is {date.today().isoformat()}. The reports are in SGD." in system["content"]
    # It is offered what reads the books, and no more.
    offered = sorted(tool["function"]["name"] for tool in first["tools"])
    assert offered == sorted([*(name for name, _ in EVERYTHING), "propose_change", "read_skill"])
    # Under the answer: the pages that show what it was made from, and how much is open. The payers are on the list of
    # what is open, which the last link leads to.
    still_open = len(owner.get("/to-confirm").json()["items"])
    assert still_open > 1
    assert links_of_the_last(owner, session) == [*BEHIND, (f"{still_open} open", "/todo")]
    assert owner.get(f"/chat/sessions/{session}").json()["items"][0]["links"] == []  # none under a question

    # What the model got is what the reports and the files say.
    got = tool_results(second)
    sheet = report(owner, "balance-sheet", **AS_OF)
    income = report(owner, "income-statement", **PERIOD)
    flow = report(owner, "cash-flow", **PERIOD)
    # The cards carry the same figures, as data: no word of the reply is read for them.
    cards = owner.get(f"/chat/sessions/{session}").json()["items"][-1]["cards"]
    assert [(of["kind"], of["figure"]) for of in cards] == [
        ("metric", "net_worth"),
        ("chart", "income_spending"),
        ("metric", "net_cash_flow"),
        ("metric", "total_out"),
    ]
    worth, months, moved, out = cards
    assert (Decimal(worth["amount"]), Decimal(moved["amount"])) == (
        Decimal(sheet["net_assets"]),
        Decimal(flow["summary"]["net_cash_flow"]),
    )
    assert sum(Decimal(of["values"][1]) for of in months["points"]) == Decimal(income["total_expenses"])
    assert Decimal(out["amount"]) == money(row for row in LISTED if row.category != "TRANSFER")
    assert worth["href"] == BEHIND[0][1]
    for name in ("total_assets", "total_liabilities", "net_assets"):
        assert Decimal(got["get_balance_sheet"][name]) == Decimal(sheet[name]), name
    assert Decimal(sheet["total_assets"]) > 0
    for name in ("total_income", "total_expenses", "net_income"):
        assert Decimal(got["get_income_statement"][name]) == Decimal(income[name]), name
    groceries = {line["name"]: line["amount"] for line in got["get_income_statement"]["expenses"]}[
        "Expense - Groceries"
    ]
    assert Decimal(groceries) == money(paid_for("GROCERIES")) == Decimal("130.20")
    assert {key: Decimal(value) for key, value in got["get_cash_flow"]["summary"].items()} == {
        key: Decimal(value) for key, value in flow["summary"].items()
    }
    assert got["get_holdings"]["holdings"] == []
    assert got["get_accounts"]["accounts"] == len(owner.get("/accounts").json()["items"]) > 0

    files = got["get_statements_overview"]
    assert (files["files"], files["could_not_be_read"], files["not_yet_in_the_books"]) == (len(CSV_FILES), 0, 0)
    assert {of["name"] for of in files["items"]} == set(CSV_FILES)
    assert got["get_open_points"]["open_points"] == len(owner.get("/to-confirm").json()["items"])

    rows = got["search_transactions"]
    assert rows["matches"] == len(LISTED) < sum(len(LEDGER.listed(of)) for of in CSV_STATEMENTS)  # exports overlap
    # What moved between own accounts is added up apart: it is no income and no spending.
    assert [(of["direction"], of["between_own_accounts"], Decimal(of["total"])) for of in rows["totals"]] == [
        ("in", True, money(paid_for("TRANSFER"))),
        ("out", False, money(row for row in LISTED if row.category != "TRANSFER")),
    ]
    assert sorted((of["date"], of["text"], Decimal(of["amount"])) for of in rows["rows"]) == sorted(
        (row.day.isoformat(), text, abs(row.amount)) for row, text in LISTED.items()
    )

    # The search narrows by payer, date, amount and category, and adds up everything that matches.
    one = next(row for row, text in LISTED.items() if "NUR FARAH" in text)
    model.turns = [
        [("search_transactions", {"text": "nur farah"})],
        "Once.",
        [("search_transactions", {"direction": "out", "min_amount": 40, "max_amount": 100, "limit": 1})],
        "Three.",
        [("search_transactions", {"category": "GROCERIES", "start_date": one.day.isoformat(), "order": "largest"})],
        "Some.",
    ]
    answered(ask(owner, "How often did I pay Nur Farah?", session))
    found = tool_results(model.chats[-1])["search_transactions"]
    assert [(of["date"], Decimal(of["amount"])) for of in found["rows"]] == [(one.day.isoformat(), abs(one.amount))]
    # The earlier turn of the conversation goes with the question.
    assert [(of["role"], of["content"]) for of in model.chats[-2]["messages"][1:]] == [
        ("user", "What did I spend on groceries?"),
        ("assistant", f"You paid SGD 130.20 for groceries.\n\n{DISCLAIMER}"),
        ("user", "How often did I pay Nur Farah?"),
    ]

    answered(ask(owner, "Which payments were between 40 and 100?", session))
    found = tool_results(model.chats[-1])["search_transactions"]
    between = [row for row in LISTED if row.amount < 0 and 40 <= -row.amount <= 100]
    assert (found["matches"], len(found["rows"])) == (len(between), 1) and len(between) > 1
    assert [(of["direction"], Decimal(of["total"])) for of in found["totals"]] == [("out", money(between))]

    answered(ask(owner, "And groceries since then?", session))
    found = tool_results(model.chats[-1])["search_transactions"]
    since = sorted((abs(row.amount) for row in paid_for("GROCERIES") if row.day >= one.day), reverse=True)
    assert [Decimal(of["amount"]) for of in found["rows"]] == since

    # The conversation is kept, to read and to delete. The books are what they were.
    [listed] = owner.get("/chat/sessions").json()["items"]
    assert (listed["id"], listed["title"]) == (session, "What did I spend on groceries?")
    messages = owner.get(f"/chat/sessions/{session}").json()["items"]
    assert [of["role"] for of in messages] == ["user", "assistant"] * 4
    assert messages[-1]["content"] == f"Some.\n\n{DISCLAIMER}"
    assert books_without_ids(owner) == before

    # Another user asks for everything, and in the words of the first.
    other = sign_in(start(REGISTRATION_OPEN="true", **model.settings), "other@example.com")
    model.chats.clear()
    model.turns = [EVERYTHING, "You have no records."]
    theirs_is = answered(ask(other, "What did I spend on groceries?"))
    assert links_of_the_last(other, theirs_is) == [*BEHIND, ("To do", "/todo")]  # nothing of theirs is open
    theirs = tool_results(model.chats[-1])
    assert theirs["get_balance_sheet"]["assets"] == theirs["get_balance_sheet"]["liabilities"] == []
    assert Decimal(theirs["get_balance_sheet"]["total_assets"]) == 0
    assert "total_expenses" not in theirs["get_income_statement"]
    assert theirs["get_cash_flow"]["lines"] == []
    assert theirs["get_holdings"]["holdings"] == theirs["get_statements_overview"]["items"] == []
    assert theirs["get_statements_overview"]["files"] == theirs["get_open_points"]["open_points"] == 0
    assert theirs["get_accounts"]["items"] == []
    assert (theirs["search_transactions"]["matches"], theirs["search_transactions"]["rows"]) == (0, [])
    assert (theirs["get_payer_history"]["payers"], theirs["get_payer_history"]["items"]) == (0, [])
    everything_sent = json.dumps(model.chats)
    for of_the_first in [*LISTED.values(), *CSV_FILES]:
        assert of_the_first not in everything_sent, of_the_first
    # A conversation of the first is not there for it, to go on with or to read.
    refused = other.post("/chat", json={"message": "What did they say?", "session_id": session})
    nobodys = other.post("/chat", json={"message": "What did they say?", "session_id": str(uuid.uuid4())})
    assert (refused.status_code, refused.json()["detail"]) == (404, nobodys.json()["detail"])
    assert len(model.chats) == 2
    assert session not in [of["id"] for of in other.get("/chat/sessions").json()["items"]]

    assert owner.delete(f"/chat/sessions/{session}").status_code == 204
    assert owner.get(f"/chat/sessions/{session}").status_code == 404
    assert owner.get("/chat/sessions").json() == {"items": []}


@pytest.mark.uc("UC-50")
def test_the_model_is_told_of_an_argument_that_does_not_fit_and_asks_again(start, sign_in, model):
    owner = sign_in(start(**model.settings))
    model.turns = [
        [("search_transactions", {"start_date": "2026-02-30"})],
        [("search_transactions", {"start_date": "2026-02-28"})],
        "没有记录。",
    ]

    events = ask(owner, "二月底以后有哪些支出？")

    answered(events)
    assert said(events) == "没有记录。\n\n以上分析仅供参考。"  # the reply to a question in Chinese
    refused = model.chats[1]["messages"][-1]
    assert refused["role"] == "tool" and "start_date" in refused["content"]
    assert tool_results({"messages": model.chats[2]["messages"][-2:]})["search_transactions"]["matches"] == 0


@pytest.mark.uc("UC-17")
def test_a_question_about_an_item_of_a_page_survives_a_reply_that_breaks_off(start, sign_in, work, model, read_files):
    a_model_of_the_books(model)
    owner = sign_in(start(REGISTRATION_OPEN="true", **model.settings))
    work(**model.settings)
    for name, content in CSV_FILES.items():
        upload(owner, name, content)
    read_files(owner)
    booked(owner)
    # The question is about one item that the page lists, with what the page shows of it.
    point = next(of for of in owner.get("/to-confirm").json()["items"] if of["name"] == "PAYNOW TO NUR FARAH")
    [movement] = point["movements"]
    text, day, amount = movement["text"], movement["day"], movement["amount"]
    question = f'What was "{text}", {amount} {point["currency"]} paid on {day}?'
    search = [("search_transactions", {"text": text, "start_date": day, "end_date": day})]

    model.turns = [search, Breaks("It was a ")]
    events = ask(owner, question)

    assert said(events) == "It was a "  # what came is shown, and then why there is no more
    name, data = events[-1]
    assert name == "error" and "ask it again" in data["error"]
    assert "stand-in" not in data["error"]  # what the provider said is not passed on
    assert owner.get("/chat/sessions").json() == {"items": []}

    # Asked again, it is answered, and kept once.
    model.chats.clear()
    model.turns = [search, "It was a payment to a person."]
    session = answered(ask(owner, question))
    [found] = tool_results(model.chats[-1])["search_transactions"]["rows"]
    assert (found["date"], found["text"], Decimal(found["amount"]), found["file"]) == (
        day,
        text,
        Decimal(amount),
        "sc-paynow-2026-01.csv",
    )
    assert [of["role"] for of in model.chats[0]["messages"]] == ["system", "user"]  # nothing of the broken try
    kept = owner.get(f"/chat/sessions/{session}").json()["items"]
    assert [of["content"] for of in kept] == [question, f"It was a payment to a person.\n\n{DISCLAIMER}"]

    # A follow-up that breaks off leaves the conversation as it was.
    model.turns = [Breaks("Also ")]
    assert ask(owner, "And the rest?", session)[-1][0] == "error"
    assert owner.get(f"/chat/sessions/{session}").json()["items"] == kept

    # Without a model the app says so before opening the stream.
    bare = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    refused = bare.post("/chat", json={"message": question})
    assert refused.status_code == 503 and refused.json()["detail"].startswith("No AI model is set up")
    assert bare.get("/chat/sessions").json() == {"items": []}


# The list of a third account of the broker, in another currency than the reports.
DOLLAR_LIST = (
    b"Holdings of,555-000-3333,As of,2026-03-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency\n"
    b"QZU,Quartz Dollar Fund,3,20.00,60.00,USD\n"
)
NUMBERS = ("units", "price", "value", "amount", "cost")
TEXTS = ("account", "symbol", "name", "currency", "price_date", "statement_date")


@pytest.mark.uc("UC-50")
def test_the_chat_reads_what_is_held_and_only_of_who_asks(start, sign_in, work, model, rates, read_files):
    model.says("Holdings of", EXPORT)
    rates.closes["USDSGD"] = "1.35"
    owner = sign_in(start(REGISTRATION_OPEN="true", **model.settings, **rates.settings))
    work(**model.settings, **rates.settings)
    for name, content in (("march-1.csv", MARCH_FIRST), ("march-2.csv", MARCH_SECOND), ("dollars.csv", DOLLAR_LIST)):
        upload(owner, name, content)
        read_files(owner)
    booked(owner)
    state(owner, "600.00", "QZX", "2026-04-15")  # a price that a person states, newer than the lists

    model.turns = [[("get_holdings", {"as_of_date": "2026-04-20"})], "You hold six things."]
    answered(ask(owner, "What do I hold?"))
    got = tool_results(model.chats[-1])["get_holdings"]

    def read(of: dict) -> tuple:
        amounts = [None if of[key] is None else Decimal(of[key]) for key in NUMBERS]
        return (*(of[key] for key in TEXTS), *amounts)

    first, second, third = (f"Harbour Brokers {number}" for number in ("1111", "2222", "3333"))
    listed, stated = "2026-03-31", "2026-04-15"
    fund, money_fund = "Quartz Index Fund", "Harbour Money Fund"
    assert sorted(map(read, got["holdings"]), key=str) == sorted(
        [
            (first, "QZW", "Quartz Warrant", "SGD", listed, listed, 7, None, None, None, None),
            (first, "QZX", fund, "SGD", stated, listed, 10, 600, 6000, 6000, None),
            (first, "QZY", "Quartz Bond Fund", "SGD", listed, listed, 40, 25, 1000, 1000, None),
            (
                second,
                None,
                money_fund,
                "SGD",
                listed,
                listed,
                Decimal("1000.5"),
                1,
                Decimal("1000.5"),
                Decimal("1000.5"),
                None,
            ),
            (second, "QZX", fund, "SGD", stated, listed, 4, 600, 2400, 2400, None),
            (third, "QZU", "Quartz Dollar Fund", "USD", listed, listed, 3, 20, 60, 81, None),
        ],
        key=str,
    )
    assert (got["currency"], Decimal(got["total"]), got["as_of_date"]) == ("SGD", Decimal("10481.5"), "2026-04-20")

    other = sign_in(start(REGISTRATION_OPEN="true", **model.settings, **rates.settings), "other@example.com")
    model.chats.clear()
    model.turns = [[("get_holdings", {"as_of_date": "2026-04-20"})], "Nothing."]
    answered(ask(other, "What do I hold?"))
    theirs = tool_results(model.chats[-1])["get_holdings"]
    assert (theirs["holdings"], Decimal(theirs["total"])) == ([], 0)
    assert "Harbour" not in json.dumps(model.chats) and "Quartz" not in json.dumps(model.chats)


def test_secrets_of_the_chat_are_masked_and_amounts_and_days_are_not(start, sign_in, model):
    owner = sign_in(start(REGISTRATION_OPEN="true", **model.settings))
    secrets = ["4111 1111 1111 1111", "5500-0000-0000-0004", "3782 822463 10005", "123456789012", "4821", "739"]
    secrets += ["482913", "Hunter2x!", "abc123def456", "eyJhbGciOiJ9.payload.sig", "sk-live-secret987654321"]
    typed = (
        "Cards {}, {} and {}, account {}, PIN {}, cvv: {}, OTP {}, password is {} api_key={} Bearer {} and {}. "
    ).format(*secrets)
    # What a question is about stays as typed: amounts, days, a number of a statement and the word PIN alone.
    asked = "Did I pay 1,250,000.00 or 1500000 on 2026-03-31 (20260301-20260331), what is a PIN?"
    masked = (
        "Cards [REDACTED], [REDACTED] and [REDACTED], account [REDACTED], PIN [REDACTED], cvv: [REDACTED], "
        "OTP [REDACTED], password is [REDACTED] api_key=[REDACTED] Bearer [REDACTED] and [REDACTED]. "
    )

    # The model writes such things too, a few characters at a time: they leave the app as little as what was typed.
    written = f"Your card is 4111 1111 1111 1111 and your password: Hunter3y! You paid 1,250.00. {'Fine. ' * 20}"
    model.turns = [tuple(written[at : at + 7] for at in range(0, len(written), 7)), "You asked."]
    events = ask(owner, typed + asked)
    session = answered(events)

    reply = written.replace("4111 1111 1111 1111", "[REDACTED]").replace("Hunter3y!", "[REDACTED]")
    assert said(events) == f"{reply}\n\n{DISCLAIMER}"
    kept = owner.get(f"/chat/sessions/{session}").json()["items"]
    assert [of["content"] for of in kept] == [masked + asked, f"{reply}\n\n{DISCLAIMER}"]
    assert owner.get("/chat/sessions").json()["items"][0]["title"] == (masked + asked)[:60]
    answered(ask(owner, "And then?", session))
    sent = json.dumps([request["messages"] for request in model.chats])
    assert masked + asked in sent
    assert [secret for secret in (*secrets, "Hunter3y!") if secret in sent] == []


@pytest.mark.uc("UC-50", "UC-52")
def test_a_change_that_the_chat_proposes_is_made_only_when_the_person_confirms_it(
    start, sign_in, work, model, read_files
):
    a_model_of_the_books(model)
    owner = sign_in(start(**model.settings))
    work(**model.settings)
    for name, content in CSV_FILES.items():
        upload(owner, name, content)
    read_files(owner)
    booked(owner)
    one = owner.get("/transactions", params={"end": "2026-03-31"}).json()["items"][0]

    def lines() -> list[tuple]:
        found = owner.get(f"/transactions/{one['id']}").json()["lines"]
        return [(of["category"], of["amount"]) for of in found]

    before = lines()
    model.turns = [
        [("propose_change", {"transaction_id": one["id"], "category": "MEMBERSHIP"})],
        [("propose_change", {"transaction_id": "00000000-0000-0000-0000-000000000001", "category": "MEMBERSHIP"})],
        "Confirm it on the card below.",
    ]

    session = answered(ask(owner, "That one was a membership."))

    answer = owner.get(f"/chat/sessions/{session}").json()["items"][-1]
    (proposed,) = answer["proposals"]
    assert (proposed["transaction_id"], proposed["aspect"], proposed["category"]) == (
        one["id"],
        "category",
        "MEMBERSHIP",
    )
    # The card has the code of the books; the model, which may quote what it reads, has the name.
    told = next(of["content"] for of in model.chats[1]["messages"] if of["role"] == "tool")
    assert json.loads(told)["proposed"]["category"] == "Membership" and "MEMBERSHIP" not in told
    assert lines() == before and owner.get(f"/transactions/{one['id']}").json()["changes"] == []
    assert "No movement has these ids" in model.chats[-1]["messages"][-1]["content"]

    said = owner.post(
        f"/transactions/{proposed['transaction_id']}/words",
        json={"aspect": "category", "category": proposed["category"], "row_id": proposed["row_id"]},
    )

    assert said.status_code == 204, said.text
    assert "MEMBERSHIP" in [category for category, _ in lines()]
    # The answer is kept, so the card does not ask again.
    assert proposed["answer"] is None
    path = f"/chat/messages/{answer['id']}/proposals"
    assert owner.post(f"{path}/0", json={"answer": "done"}).status_code == 204
    assert owner.post(f"{path}/1", json={"answer": "done"}).status_code == 404
    kept = owner.get(f"/chat/sessions/{session}").json()["items"][-1]["proposals"]
    assert [of["answer"] for of in kept] == ["done"]
