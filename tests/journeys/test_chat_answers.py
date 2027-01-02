"""What the chat says of money in several currencies, what the card under an answer shows, and what the model is told
to call things. Every figure is invented."""

import json
import re
from decimal import ROUND_HALF_UP, Decimal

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
    "PAGE TURNER": "GROCERIES",  # two currencies under one category
}
PERIOD = {"start_date": "2026-05-01", "end_date": "2026-05-31"}
# Cash taken out is spending that is still to confirm: its category and the line that counts it have two names.
CASH = (
    b"Account,111-222-333\n"
    b"Date,Details,Amount,Currency,Balance\n"
    b"2026-05-02,PAY ACME,1000.00,SGD,1100.00\n"
    b"2026-05-14,ATM WITHDRAWAL,-200.00,SGD,900.00\n"
    b"2026-05-16,CORNER BAKERY,-60.00,SGD,840.00\n"
    b"2026-05-18,CORNER STALL,-15.00,SGD,825.00\n"
)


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
def test_the_model_is_given_names_and_one_total_for_each_line(books, model):
    model.turns = [
        [
            ("get_income_statement", PERIOD),
            ("search_transactions", {"direction": "out"}),
            ("get_payer_history", {"direction": "out"}),
            ("get_balance_sheet", {"as_of_date": "2026-05-31"}),
            ("get_cash_flow", PERIOD),
            ("get_accounts", {}),
            ("get_open_points", {}),
        ],
        "好的。",
    ]

    answered(ask(books, "五月花了什么？"))

    got = tool_results(model.chats[-1])
    # No code of the books is in what the model reads.
    codes = [*Category, *("asset", "liability", "expense", "bank", "which_account", "payer")]
    told = json.dumps(got, ensure_ascii=False)
    assert [code for code in codes if f': "{code}"' in told] == []
    categories = {of["text"]: of["category"] for of in got["search_transactions"]["rows"]}
    assert (categories["CORNER BAKERY"], categories["SKI LODGE"]) == ("日用食品", "旅行")
    assert {"日用食品"} <= {name for of in got["get_payer_history"]["items"] for name in of["categories"]}
    # Every line of a report is in the base currency, and says what it is made of where that is another money.
    statement = got["get_income_statement"]
    (groceries,) = [of for of in statement["expenses"] if of["name"].startswith("支出 · 日用食品")]
    assert (groceries["name"], Decimal(groceries["amount"]), groceries["currency"]) == ("支出 · 日用食品", 150, "SGD")
    made_of = [(of["paid_in"], Decimal(of["paid"]), Decimal(of["as_SGD"])) for of in groceries["amount_is_made_of"]]
    assert sorted(made_of) == [("SGD", 60, 60), ("USD", 30, 90)]
    assert sum(Decimal(of["amount"]) for of in statement["expenses"]) == Decimal(statement["total_expenses"])
    (flow,) = [of for of in got["get_cash_flow"]["lines"] if of["name"].endswith("日用")]
    assert Decimal(flow["amount"]) == -150
    (out,) = got["search_transactions"]["totals_of_all_currencies"]
    assert (out["direction"], out["total_in_base_currency"]) == ("out", None)  # no rate of CHF: a part is no total


@pytest.mark.uc("UC-50")
def test_every_listed_payment_says_which_line_of_the_income_statement_counts_it(
    start, sign_in, work, model, read_files
):
    model.judges = judged_as(SAID | {"ATM WITHDRAWAL": "CASH_WITHDRAWAL", "CORNER STALL": "TO_CONFIRM"})
    model.says("CORNER BAKERY", LAYOUT)
    app = sign_in(start(**model.settings))
    work(**model.settings)
    upload_all(app, read_files, {"cash.csv": CASH})
    model.turns = [
        [
            ("get_income_statement", PERIOD),
            ("search_transactions", {}),
            ("get_payer_history", {}),
            ("get_open_points", {}),
        ],
        "好的。",
    ]

    answered(ask(app, "五月花了什么？"))

    got = tool_results(model.chats[-1])
    rows = {of["text"]: of for of in got["search_transactions"]["rows"]}
    assert rows["ATM WITHDRAWAL"]["category"] == "取现"
    where = {text: of["counted_under"] for text, of in rows.items()}
    assert where == {
        "ATM WITHDRAWAL": "spending, line 支出 · 待确认: 200.00 SGD",
        "CORNER BAKERY": "spending, line 支出 · 日用食品: 60.00 SGD",
        "CORNER STALL": "spending, line 支出 · 待确认: 15.00 SGD",
        "PAY ACME": "income, line 收入 · 工资: 1000.00 SGD",
    }
    statement = got["get_income_statement"]
    lines = {of["name"]: Decimal(of["amount"]) for of in statement["expenses"]}
    assert lines == {"支出 · 待确认": 215, "支出 · 日用食品": 60}
    for of in got["get_payer_history"]["items"]:
        assert [said for _, _, said, *_ in of["by_day"]] == [where[of["payer"]]]
    (open_one,) = [of for of in got["get_open_points"]["items"] if of["name"] == "CORNER STALL"]
    assert open_one["counted_under"] == where["CORNER STALL"]

    # Where each can be handled is what the pages say: the list of what is open, else the mark of the audit.
    listed = {of["name"] for of in app.get("/to-confirm").json()["items"]}
    assert listed == {"CORNER STALL"}
    marked = {of["memo"] for of in app.get("/transactions", params={"status": "to_look"}).json()["items"]}
    assert marked == {"ATM WITHDRAWAL", "CORNER STALL"}
    audit = 'not listed on "要你处理": it is marked on the page "审计", open the transaction there'
    withdrawal = f"{audit} to say what it was, or which cash account the money went to"
    handled = {"ATM WITHDRAWAL": withdrawal, "CORNER STALL": 'on the page "要你处理"'}
    nothing = "nothing waits on it"
    assert {text: of["handle_on"] for text, of in rows.items()} == handled | {
        "CORNER BAKERY": nothing,
        "PAY ACME": nothing,
    }
    assert {of["payer"]: of["by_day"][0][3:] for of in got["get_payer_history"]["items"]} == {
        of["payer"]: [handled[of["payer"]]] if of["payer"] in handled else []
        for of in got["get_payer_history"]["items"]
    }
    assert open_one["handle_on"] == 'the page "要你处理"'
    (unsure,) = [of for of in statement["expenses"] if of["to_confirm"]]
    assert set(unsure["handle_on"].split("; ")) == set(handled.values())
    assert all("handle_on" not in of for of in statement["expenses"] if not of["to_confirm"])


@pytest.mark.uc("UC-50")
def test_the_chat_is_given_money_as_the_pages_show_it(books, model):
    rate = {"currency": "USD", "day": "2026-05-01", "rate": "3.14159"}
    assert books.put("/exchange-rates", json=rate).status_code == 204
    sheet = report(books, "balance-sheet", as_of_date="2026-05-31")
    statement = report(books, "income-statement", **PERIOD)
    assert Decimal(statement["total_expenses"]) == Decimal("204.2477")  # 60 SGD, 5000 JPY and 30 USD
    model.turns = [
        [
            ("get_balance_sheet", {"as_of_date": "2026-05-31"}),
            ("get_income_statement", PERIOD | {"asked": "spending"}),
            ("search_transactions", {"text": "PAGE TURNER"}),
        ],
        "Here.",
    ]

    session = answered(ask(books, "How much?"))

    got = tool_results(model.chats[-1])

    def shown(amount: str) -> str:
        return str(Decimal(amount).quantize(Decimal("0.01"), ROUND_HALF_UP))

    # The totals are those of the reports, rounded once: not the sum of rounded lines.
    for name in ("total_assets", "total_liabilities", "net_assets"):
        assert got["get_balance_sheet"][name] == shown(sheet[name]), name
    assert got["get_income_statement"]["total_expenses"] == "204.25"
    (row,) = got["search_transactions"]["rows"]
    assert (row["amount"], row["in_base_currency"]) == ("30.00", "94.25")
    assert row["counted_under"].endswith(": 30.00 USD")
    cards = books.get(f"/chat/sessions/{session}").json()["items"][-1]["cards"]
    assert [of["amount"] for of in cards if of["kind"] == "metric"] == [shown(sheet["net_assets"]), "204.25"]
    assert not re.search(r"\d+\.\d{3}", json.dumps(got, ensure_ascii=False))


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
        assert (shown["kind"], shown["figure"], Decimal(shown["amount"])) == (
            "metric",
            figure,
            Decimal(statement[total]),
        )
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
        assert [code for code in Category if re.search(rf"\b{code}\b", system)] == []
    for word in ("日用食品", "还信用卡", '"要你处理"', '"原始记录"', '"审计"', '"偏好"'):
        assert word in chinese, word
    assert '"To do"' not in chinese
    assert '"To do"' in english and "Groceries" in english and "日用食品" not in english
