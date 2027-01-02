"""What the chat says of money in several currencies, what the card under an answer shows, and what the model is told
to call things. Every figure is invented."""

import re
from decimal import Decimal

import pytest
from chat_client import answered, ask, tool_results
from household_books import report
from test_file_page import judged_as
from test_to_confirm import upload_all

from wealth_book.book import Category

# The raw amounts of what went out run one way, and what they are worth the other. No rate of CHF is known.
MAY = (
    b"Account,111-222-333\n"
    b"Date,Details,Amount,Currency,Balance\n"
    b"2026-05-02,PAY ACME,1000.00,SGD,1100.00\n"
    b"2026-05-03,NOODLE BAR,-5000.00,JPY,20000.00\n"
    b"2026-05-04,SKI LODGE,-999.00,CHF,1001.00\n"
    b"2026-05-07,CORNER BAKERY,-60.00,SGD,1040.00\n"
    b"2026-05-09,PAGE TURNER,-30.00,USD,220.00\n"
)
LAYOUT = {
    "header_line": 1,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "in",
    "currency_column": 3,
    "balance": 4,
    "account_cell": [0, 1],
}
SAID = {
    "PAY ACME": "SALARY",
    "NOODLE BAR": "DINING",
    "SKI LODGE": "TRAVEL",
    "CORNER BAKERY": "GROCERIES",
    "PAGE TURNER": "SHOPPING",
}
PERIOD = {"start_date": "2026-05-01", "end_date": "2026-05-31"}


@pytest.fixture
def books(start, sign_in, work, model, read_files):
    model.judges = judged_as(SAID)
    model.says("CORNER BAKERY", LAYOUT)
    app = sign_in(start(**model.settings))
    work(**model.settings)
    for currency, rate in (("USD", "3"), ("JPY", "0.01")):
        said = {"currency": currency, "day": "2026-05-01", "rate": rate}
        assert app.put("/exchange-rates", json=said).status_code == 204
    upload_all(app, read_files, {"may.csv": MAY})
    return app


def worth(value: str | None) -> Decimal | None:
    return None if value is None else Decimal(value)


@pytest.mark.uc("UC-50")
def test_the_chat_ranks_money_of_several_currencies_by_what_it_is_worth(books, model):
    model.turns = [
        [
            ("search_transactions", {"direction": "out", "order": "largest"}),
            ("get_payer_history", {"direction": "out"}),
        ],
        "The book shop.",
    ]

    answered(ask(books, "Who got the most of my money?"))

    got = tool_results(model.chats[-1])
    ranked = [("PAGE TURNER", 30, 90), ("CORNER BAKERY", 60, 60), ("NOODLE BAR", 5000, 50), ("SKI LODGE", 999, None)]
    rows = got["search_transactions"]
    assert [(of["text"], Decimal(of["amount"]), worth(of["in_base_currency"])) for of in rows["rows"]] == ranked
    assert (rows["base_currency"], rows["no_rate_for"]) == ("SGD", ["CHF"])
    assert {of["currency"]: worth(of["total_in_base_currency"]) for of in rows["totals"]} == {
        "CHF": None,
        "JPY": 50,
        "SGD": 60,
        "USD": 90,
    }
    payers = got["get_payer_history"]
    assert [
        (of["payer"], Decimal(of["total"]), worth(of["total_in_base_currency"])) for of in payers["items"]
    ] == ranked
    assert (payers["base_currency"], payers["no_rate_for"]) == ("SGD", ["CHF"])


@pytest.mark.uc("UC-50")
def test_the_card_under_an_answer_shows_the_figure_that_was_asked_for(books, model):
    statement = report(books, "income-statement", **PERIOD)
    assert (Decimal(statement["total_income"]), Decimal(statement["total_expenses"])) == (1000, 200)

    def card(**asked: str) -> dict:
        model.turns = [[("get_income_statement", PERIOD | asked)], "Here."]
        session = answered(ask(books, "How much?"))
        [shown] = books.get(f"/chat/sessions/{session}").json()["items"][-1]["cards"]
        return shown

    for asked, figure, total in (
        ("spending", "total_out", "total_expenses"),
        ("income", "total_in", "total_income"),
        ("profit", "net_income", "net_income"),
    ):
        shown = card(asked=asked)
        assert (shown["kind"], shown["figure"], shown["amount"]) == ("metric", figure, statement[total]), asked
    # Asked for none of them alone: both sides, also of one month.
    shown = card()
    assert (shown["kind"], shown["figure"]) == ("chart", "income_spending")
    assert [(of["label"], [Decimal(value) for value in of["values"]]) for of in shown["points"]] == [
        ("2026-05", [1000, 200])
    ]


def test_the_model_is_told_what_the_pages_call_things(start, sign_in, model):
    app = sign_in(start(**model.settings))

    def told(question: str) -> str:
        model.chats.clear()
        model.turns = ["Yes."]
        answered(ask(app, question))
        return model.chats[0]["messages"][0]["content"]

    chinese, english = told("我买菜花了多少？"), told("What did groceries cost?")

    for system in (chinese, english):
        assert [code for code in Category if not re.search(rf"^{code} = .", system, re.M)] == []
    for line in ("GROCERIES = 日用食品", "Expense - Groceries = 支出 · 日用食品", "Living = 生活开销"):
        assert f"\n{line}\n" in chinese, line
    assert "\nGROCERIES = Groceries\n" in english and "日用食品" not in english
