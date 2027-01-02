"""Subscriptions and unusual payments: the model finds them by its skills, from what the user's files say. The stand-in
reads a skill and the payer history; what is asserted is what it was given for that. The exports are invented."""

import json
from decimal import Decimal

import pytest
from chat_client import answered, ask, tool_results
from household_books import booked
from test_csv import upload
from test_to_confirm import LAYOUT, export

# A quarter of one account: a price goes up in March, a cafe takes 8.50 twice on one day, and once a large sum leaves.
QUARTER = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-03-31", "5000.00", "11862.80",
    "2026-01-02,PAY ACME,3000.00",
    "2026-01-05,STREAMBOX PLUS,-12.90",
    "2026-01-07,ORBIT GYM,-60.00",
    "2026-01-15,CAFE LUMEN,-8.50",
    "2026-02-02,PAY ACME,3000.00",
    "2026-02-05,STREAMBOX PLUS,-12.90",
    "2026-02-07,ORBIT GYM,-60.00",
    "2026-02-20,CAFE LUMEN,-8.50",
    "2026-02-20,CAFE LUMEN,-8.50",
    "2026-03-02,PAY ACME,3000.00",
    "2026-03-05,STREAMBOX PLUS,-15.90",
    "2026-03-07,ORBIT GYM,-60.00",
    "2026-03-18,NOVA APPLIANCES,-1890.00",
)  # fmt: skip
# March once more, as a second export: its rows are the same payments.
MARCH_AGAIN = export(
    "Everyday account of", "111-222-333", "2026-03-01", "2026-03-31", "10828.70", "11862.80",
    "2026-03-02,PAY ACME,3000.00",
    "2026-03-05,STREAMBOX PLUS,-15.90",
    "2026-03-07,ORBIT GYM,-60.00",
    "2026-03-18,NOVA APPLIANCES,-1890.00",
)  # fmt: skip
SAID = {
    "PAY ACME": "SALARY",
    "STREAMBOX PLUS": "ENTERTAINMENT",
    "ORBIT GYM": "MEMBERSHIP",
    "CAFE LUMEN": "DINING",
    "NOVA APPLIANCES": "SHOPPING",
}


def judges(payers: list[dict]) -> list[dict]:
    return [{"index": of["index"], "category": SAID[of["text"]], "why": "printed"} for of in payers]


def days_and_amounts(item: dict) -> list:
    return [[day, amount] for day, amount, _counted in item["by_day"]]


def history(*payments: tuple[str, str]) -> list[list[str]]:
    return [[day, f"{Decimal(amount):.4f}"] for day, amount in payments]


@pytest.mark.uc("UC-49")
def test_the_model_reads_a_skill_and_every_payment_of_every_payer(start, sign_in, work, model, read_files):
    model.judges = judges
    model.says("Everyday account of", LAYOUT)
    owner = sign_in(start(REGISTRATION_OPEN="true", **model.settings))
    work(**model.settings)
    upload(owner, "quarter.csv", QUARTER)
    upload(owner, "march-again.csv", MARCH_AGAIN)
    read_files(owner)
    booked(owner)

    model.turns = [
        [("read_skill", {"name": "recurring_payments"})],
        [("get_payer_history", {"direction": "out"})],
        "Streambox Plus and Orbit Gym come back every month.",
    ]
    session = answered(ask(owner, "Which subscriptions do I have?"))

    system = model.chats[0]["messages"][0]["content"]
    assert "call `read_skill`" in system
    for skill in ("recurring_payments", "unusual_payments"):
        assert f"\n- {skill}: " in system
    skill = model.chats[1]["messages"][-1]["content"]
    assert skill.startswith("subscriptions, bills and other payments that come back")
    assert "get_payer_history" in skill

    found = tool_results(model.chats[2])["get_payer_history"]
    assert (found["first_day"], found["last_day"], found["payers"]) == ("2026-01-02", "2026-03-18", 4)
    by_payer = {
        of["payer"]: (of["categories"], of["payments"], of["total"], days_and_amounts(of)) for of in found["items"]
    }
    assert [of["payer"] for of in found["items"]] == ["NOVA APPLIANCES", "ORBIT GYM", "STREAMBOX PLUS", "CAFE LUMEN"]
    # Each payment once, though two files list March: the new price, and the two on one day, are there to be seen.
    assert by_payer["STREAMBOX PLUS"] == (
        ["Entertainment"],
        3,
        "41.7000",
        history(("2026-01-05", "12.90"), ("2026-02-05", "12.90"), ("2026-03-05", "15.90")),
    )
    assert by_payer["CAFE LUMEN"] == (
        ["Dining"],
        3,
        "25.5000",
        history(("2026-01-15", "8.50"), ("2026-02-20", "8.50"), ("2026-02-20", "8.50")),
    )
    assert by_payer["ORBIT GYM"][1:3] == (3, "180.0000")
    assert by_payer["NOVA APPLIANCES"][1:] == (1, "1890.0000", history(("2026-03-18", "1890.00")))

    # The other skill, in the same conversation.
    model.turns = [
        [("read_skill", {"name": "unusual_payments"})],
        [("get_payer_history", {"text": "cafe", "start_date": "2026-02-01"})],
        "Cafe Lumen took 8.50 twice on one day.",
    ]
    answered(ask(owner, "Is anything unusual?", session))
    assert model.chats[-2]["messages"][-1]["content"].startswith("whether a payment stands out")
    found = tool_results({"messages": model.chats[-1]["messages"][-2:]})["get_payer_history"]
    [cafe] = found["items"]
    assert (cafe["payer"], cafe["payments"], cafe["total"]) == ("CAFE LUMEN", 2, "17.0000")
    assert found["first_day"] == "2026-01-02"  # how far the books reach, however the search narrows

    # Another user reads the same skill, and finds nothing of the first behind it.
    other = sign_in(start(REGISTRATION_OPEN="true", **model.settings), "other@example.com")
    model.chats.clear()
    model.turns = [
        [("read_skill", {"name": "recurring_payments"})],
        [("get_payer_history", {})],
        "There are no payments yet.",
    ]
    answered(ask(other, "Which subscriptions do I have?"))
    theirs = tool_results(model.chats[-1])
    assert theirs["get_payer_history"] == {
        "first_day": None,
        "last_day": None,
        "payers": 0,
        "base_currency": "SGD",
        "no_rate_for": [],
        "items": [],
    }
    for payer in SAID:
        assert payer not in json.dumps(model.chats), payer


# Half a year of one account: a payer that takes about 40 takes 420 once, a club stops for two months and comes back,
# and one ticket office takes 75.00 twice on a day.
HALF_YEAR = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-06-30", "2000.00", "1180.40",
    "2026-01-08,CLOUD KITCHEN,-42.00",
    "2026-01-10,BOOKWORM CLUB,-9.90",
    "2026-02-08,CLOUD KITCHEN,-40.00",
    "2026-02-10,BOOKWORM CLUB,-9.90",
    "2026-03-08,CLOUD KITCHEN,-44.00",
    "2026-03-10,BOOKWORM CLUB,-9.90",
    "2026-04-08,CLOUD KITCHEN,-41.00",
    "2026-04-18,TICKET HALL,-75.00",
    "2026-04-18,TICKET HALL,-75.00",
    "2026-05-08,CLOUD KITCHEN,-420.00",
    "2026-06-08,CLOUD KITCHEN,-43.00",
    "2026-06-10,BOOKWORM CLUB,-9.90",
)  # fmt: skip


@pytest.mark.uc("UC-49")
def test_what_stands_out_is_in_the_history_that_the_model_can_read_to_its_end(start, sign_in, work, model, read_files):
    model.judges = lambda payers: [{"index": of["index"], "category": "OTHER_EXPENSE", "why": "-"} for of in payers]
    model.says("Everyday account of", LAYOUT)
    owner = sign_in(start(**model.settings))
    work(**model.settings)
    upload(owner, "half-year.csv", HALF_YEAR)
    read_files(owner)
    booked(owner)

    # The model reads the payers two at a time, as it does where there are more than one answer of the tool lists.
    model.turns = [
        [("read_skill", {"name": "unusual_payments"})],
        [("get_payer_history", {"direction": "out", "limit": 2})],
        [("get_payer_history", {"direction": "out", "limit": 2, "offset": 2})],
        "Cloud Kitchen took 420.00 on 8 May, about ten times what it takes else.",
    ]
    session = answered(ask(owner, "Is anything unusual?"))

    pages = [json.loads(model.chats[at]["messages"][-1]["content"]) for at in (2, 3)]
    assert [(of["payers"], of["first_day"], of["last_day"]) for of in pages] == [(3, "2026-01-08", "2026-06-10")] * 2
    found = {of["payer"]: days_and_amounts(of) for page in pages for of in page["items"]}
    assert found == {
        "CLOUD KITCHEN": history(
            ("2026-01-08", "42.00"),
            ("2026-02-08", "40.00"),
            ("2026-03-08", "44.00"),
            ("2026-04-08", "41.00"),
            ("2026-05-08", "420.00"),
            ("2026-06-08", "43.00"),
        ),
        "TICKET HALL": history(("2026-04-18", "75.00"), ("2026-04-18", "75.00")),
        "BOOKWORM CLUB": history(
            ("2026-01-10", "9.90"), ("2026-02-10", "9.90"), ("2026-03-10", "9.90"), ("2026-06-10", "9.90")
        ),
    }
    # What the model says is the answer that the person reads, now and when the conversation is opened again.
    answer = owner.get(f"/chat/sessions/{session}").json()["items"][-1]["content"]
    assert answer.startswith("Cloud Kitchen took 420.00 on 8 May")
