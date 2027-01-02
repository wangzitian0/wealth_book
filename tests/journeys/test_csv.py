"""CSV exports go in, a worker reads them, and their rows come back. Every name and number is invented."""

import io
import json
import subprocess
import sys
import time
import uuid

import httpx
import pytest
from conftest import PASSWORD, ROOT
from infra2_sdk.storage import S3
from PIL import Image

# A Chinese bank: GB18030, lines above the table, Chinese column names, the currency in words, a total line.
BANK = (
    "测试银行交易流水\n"
    "账号:,6200 0000 1234 9921\n"
    "开户日期:,2020-01-01,期末余额:,31643.60\n"
    "\n"
    "交易日期,摘要,收入,支出,余额,币种\n"
    "20261103,房租,,6000.00,14000.00,人民币\n"
    "20261110,工资,18000.00,,32000.00,人民币\n"
    "20261118,超市购物,,356.40,31643.60,人民币\n"
    "合计,,18000.00,6356.40,,\n"
).encode("gb18030")
BANK_LAYOUT = {
    "header_line": 4,
    "date": 0,
    "date_format": "%Y%m%d",
    "description": [1],
    "credit": 2,
    "debit": 3,
    "balance": 4,
    "currency_column": 5,
    "currencies": {"人民币": "CNY"},
    "institution": "测试银行",
    "account_cell": [1, 1],
    "balances": [{"kind": "closing", "cell": [2, 3]}],
}

# A wallet: a column of words says whether money came in or went out; a word can say neither.
WALLET = (
    "交易时间,交易对方,收/支,金额\n"
    "2026-11-02 08:30:00,面包店,支出,¥25.50\n"
    "2026-11-03 09:00:00,朋友,收入,500.00\n"
    "2026年11月4日 10:00,自己的银行卡,不计收支,2000.00\n"
).encode("gb18030")
WALLET_LAYOUT = {
    "header_line": 0,
    "date": 0,
    "description": [1],
    "amount": 3,
    "direction": 2,
    "money_in": ["收入"],
    "money_out": ["支出"],
    "currency": "CNY",
}

# A bank that names its account and its balance above the table, and writes the day first.
SAVINGS = (
    b"Account Details For:,Sample Savings Account 120-9-467781\n"
    b"Statement as at:,30 Nov 2026\n"
    b'Available Balance:,"3,210.50"\n'
    b"\n"
    b"Transaction Date,Reference,Debit Amount,Credit Amount,Details\n"
    b'28 Nov 2026,ICT,120.00,,"HAWKER CENTRE, STALL 3"\n'
    b'25 Nov 2026,SAL,,"4,200.00",NORTHWIND STUDIOS\n'
)
SAVINGS_LAYOUT = {
    "header_line": 4,
    "date": 0,
    "date_format": "%d %b %Y",
    "description": [1, 4],
    "debit": 2,
    "credit": 3,
    "currency": "SGD",
    "account_cell": [0, 1],
    "balances": [{"kind": "available", "cell": [2, 1], "date_cell": [1, 1]}],
}

# A card: one signed column, a positive number is money spent, day before month, a byte order mark.
CARD = (
    "\ufeffDate,Merchant,Amount,Card No\n"
    "03/11/2026,COFFEE BAR,4.80,xxxx-xxxx-xxxx-4242\n"
    "04/11/2026,REFUND BOOK SHOP,(12.00),xxxx-xxxx-xxxx-4242\n"
    "05/11/2026,HOTEL DEPOSIT,pending,xxxx-xxxx-xxxx-4242\n"
    '06/11/2026,TRAVEL AGENT,"1.234,56",xxxx-xxxx-xxxx-4242\n'
    '07/11/2026,AIRLINE,"SGD 1,234.56",xxxx-xxxx-xxxx-4242\n'
    "Credit limit,,9000.00,\n"
).encode()
CARD_LAYOUT = {
    "header_line": 0,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "out",
    "card": True,
    "account_column": 3,
    "balances": [{"kind": "credit_limit", "cell": [6, 2]}],
}

# Two accounts in one export. The model does not point at the column of their numbers: its name says what it is.
TWO = (
    b"Date,Account Number,Details,Amount\n"
    b"01/11/2026,210-55-000123,SALARY,1000.00\n"
    b"02/11/2026,210-55-000987,CARD BILL,-20.00\n"
    b"03/11/2026,210-55-000123,TO 210-55-000987,-300.00\n"
)
TWO_LAYOUT = {"header_line": 0, "date": 0, "description": [2], "amount": 3, "currency": "SGD"}

FILES = {"bank.csv": BANK, "wallet.csv": WALLET, "savings.csv": SAVINGS, "card.csv": CARD}


def a_model_of_the_exports(model):
    model.says("测试银行交易流水", BANK_LAYOUT)
    model.says("交易对方", f"```json\n{json.dumps(WALLET_LAYOUT)}\n```")  # a model may fence its reply
    model.says("Sample Savings Account", SAVINGS_LAYOUT)
    model.says("COFFEE BAR", CARD_LAYOUT)
    return model


def upload(app, name, content) -> str:
    response = app.post("/files", files={"file": (name, content)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def rows_of(app) -> dict[str, list[tuple]]:
    """The rows of each file, without ids: line, date, direction, amount, currency, text, balance after."""
    names = {item["id"]: item["name"] for item in app.get("/files").json()["items"]}
    found: dict[str, list[tuple]] = {}
    for row in app.get("/source-rows").json()["items"]:
        fields = ("position", "date", "direction", "amount", "currency", "text", "balance_after")
        found.setdefault(names[row["file_id"]], []).append(tuple(row[field] for field in fields))
    return found


def headers_of(app) -> dict[str, list[tuple]]:
    """The accounts of each file: number, institution, whether it is a card, and the printed balances."""
    names = {item["id"]: item["name"] for item in app.get("/files").json()["items"]}
    found: dict[str, list[tuple]] = {}
    for header in app.get("/file-headers").json()["items"]:
        balances = [
            tuple(balance[key] for key in ("kind", "amount", "currency", "on")) for balance in header["balances"]
        ]
        account = (header["account"], header["institution"], header["card"], balances)
        found.setdefault(names[header["file_id"]], []).append(account)
    return found


def rows_by_account(app) -> dict[tuple[str, str], list[tuple]]:
    """The rows of each account of each file, in order: date, direction, amount, currency, text, balance after."""
    names = {item["id"]: item["name"] for item in app.get("/files").json()["items"]}
    numbers = {header["account_id"]: header["account"] for header in app.get("/file-headers").json()["items"]}
    found: dict[tuple[str, str], list[tuple]] = {}
    for row in app.get("/source-rows").json()["items"]:
        fields = ("date", "direction", "amount", "currency", "text", "balance_after")
        account = (names[row["file_id"]], numbers[row["account_id"]])
        found.setdefault(account, []).append(tuple(row[field] for field in fields))
    return found


BANK_ROWS = [
    (6, "2026-11-03", "out", "6000.0000", "CNY", "房租", "14000.0000"),
    (7, "2026-11-10", "in", "18000.0000", "CNY", "工资", "32000.0000"),
    (8, "2026-11-18", "out", "356.4000", "CNY", "超市购物", "31643.6000"),
    # A total is a line of the table: it has no date, and two amounts that no one of them it moved.
    (9, None, None, None, None, "", None),
]
ROWS = {
    "bank.csv": BANK_ROWS,
    "wallet.csv": [
        (2, "2026-11-02", "out", "25.5000", "CNY", "面包店", None),
        (3, "2026-11-03", "in", "500.0000", "CNY", "朋友", None),
        (4, "2026-11-04", None, "2000.0000", "CNY", "自己的银行卡", None),
    ],
    "savings.csv": [
        (6, "2026-11-28", "out", "120.0000", "SGD", "ICT HAWKER CENTRE, STALL 3", None),
        (7, "2026-11-25", "in", "4200.0000", "SGD", "SAL NORTHWIND STUDIOS", None),
    ],
    "card.csv": [
        (2, "2026-11-03", "out", "4.8000", None, "COFFEE BAR", None),
        (3, "2026-11-04", "in", "12.0000", None, "REFUND BOOK SHOP", None),
        (4, "2026-11-05", None, None, None, "HOTEL DEPOSIT", None),
        (5, "2026-11-06", "out", "1234.5600", None, "TRAVEL AGENT", None),  # a comma before the decimals
        (6, "2026-11-07", "out", "1234.5600", None, "AIRLINE", None),
        (7, None, "out", "9000.0000", None, "", None),
    ],
}
HEADERS = {
    # The balance names no currency: it is of the one that every movement of its account names.
    "bank.csv": [("9921", "测试银行", False, [("closing", "31643.6000", "CNY", None)])],
    "wallet.csv": [(None, None, False, [])],
    "savings.csv": [("7781", None, False, [("available", "3210.5000", "SGD", "2026-11-30")])],
    "card.csv": [("4242", None, True, [])],
}


@pytest.mark.uc("UC-07")
def test_a_worker_reads_every_line_of_each_export(start, sign_in, work, model, read_files):
    a_model_of_the_exports(model)
    app = sign_in(start())  # the server has no model: what is read, the worker reads
    for name, content in FILES.items():
        upload(app, name, content)

    # No worker runs: the files wait.
    time.sleep(2)
    assert {item["stage"] for item in app.get("/files").json()["items"]} == {"uploaded"}
    assert app.get("/source-rows").json() == {"items": []}
    assert model.prompts == []

    work(**model.settings)  # and a worker that starts later takes them
    files = read_files(app)
    assert {name: (item["stage"], item["reason"]) for name, item in files.items()} == {
        name: ("read", None) for name in FILES
    }
    assert rows_of(app) == ROWS
    assert headers_of(app) == HEADERS
    assert len(model.prompts) == len(FILES)

    total = [row for row in app.get("/source-rows").json()["items"] if row["position"] == 9]
    assert [row["cells"] for row in total] == [["合计", "", "18000.00", "6356.40", "", ""]]
    # The total of the one and the credit limit of the other are rows, and no transactions.
    assert [row["transaction"] for row in total] == [False]
    assert {name: item["rows"] for name, item in files.items()} == {
        "bank.csv": 3,
        "wallet.csv": 3,
        "savings.csv": 2,
        "card.csv": 5,
    }
    everything = app.get("/source-rows").json()["items"]
    assert app.get("/source-rows", params={"limit": 2, "offset": 1}).json()["items"] == everything[1:3]


def test_the_order_of_upload_changes_no_row_and_no_user_sees_the_rows_of_another(
    start, sign_in, work, model, read_files
):
    a_model_of_the_exports(model)
    work(**model.settings)
    owner = sign_in(start(REGISTRATION_OPEN="true"))
    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    for name in FILES:
        upload(owner, name, FILES[name])
    read_files(owner)
    assert other.get("/source-rows").json() == {"items": []}
    assert other.get("/file-headers").json() == {"items": []}

    for name in reversed(FILES):
        upload(other, name, FILES[name])
    read_files(other)
    assert rows_of(other) == rows_of(owner) == ROWS
    assert headers_of(other) == headers_of(owner) == HEADERS
    ids = [{row["id"] for row in app.get("/source-rows").json()["items"]} for app in (owner, other)]
    assert ids[0].isdisjoint(ids[1])


def test_a_second_job_for_a_file_that_was_read_reads_nothing(start, sign_in, work, model, read_files, database):
    a_model_of_the_exports(model)
    work(**model.settings)
    app = sign_in(start())
    file_id = upload(app, "bank.csv", BANK)
    read_files(app)
    before = app.get("/source-rows").json()["items"]

    # As an operator does in Prefect, or a redelivery: run the job of this file once more, and let it end.
    prefect = httpx.Client(base_url=database["PREFECT_API_URL"], trust_env=False)
    deployment = prefect.get(f"/deployments/name/job/{database['JOBS_QUEUE']}-job").json()["id"]
    again = {"kind": "extraction.read", "payload": {"file_id": file_id}}
    created = prefect.post(f"/deployments/{deployment}/create_flow_run", json={"parameters": again})
    assert created.status_code == 201
    deadline = time.monotonic() + 60
    while (ended := prefect.get(f"/flow_runs/{created.json()['id']}").json()["state_type"]) != "COMPLETED":
        assert time.monotonic() < deadline, ended
        time.sleep(0.2)

    assert len(model.prompts) == 1
    assert app.get("/source-rows").json()["items"] == before  # the same rows, by their ids too
    assert len(app.get("/file-headers").json()["items"]) == 1


def test_a_worker_that_is_stopped_loses_no_file(start, sign_in, work, model, read_files):
    a_model_of_the_exports(model)
    model.holds = 1  # the first answer never comes
    app = sign_in(start())
    first = work(**model.settings)
    upload(app, "bank.csv", BANK)
    deadline = time.monotonic() + 60
    while not model.prompts:
        assert time.monotonic() < deadline
        time.sleep(0.1)
    assert app.get("/files").json()["items"][0]["stage"] == "reading"

    work.stop(first)
    work(**model.settings)
    assert read_files(app)["bank.csv"]["stage"] == "read"
    assert rows_of(app) == {"bank.csv": BANK_ROWS}


NO_DATE = "No column with the date of a transaction was found in this file."
UNUSABLE = "The AI model gave an answer that cannot be used."
# What the file is, what the model says of it, and what the person is told.
UNREADABLE = {
    "binary.csv": (bytes(range(256)), None, "This file is not a text file in UTF-8 or GB18030."),
    "empty.csv": (b"", None, "This file has no rows."),
    "header-only.csv": (b"Date,Amount\n\n", None, "This file has no rows."),
    "huge-cell.csv": (b'Date,Amount\n2026-11-02,"' + b"x" * 200_000 + b'"\n', None, "This file is not a CSV table."),
    "notes.csv": (b"Note,Value\nhello,1\n", {"header_line": 0, "amount": 1}, NO_DATE),
    "dates.csv": (
        b"Day,Text\n2026-11-02,hello\n",
        {"header_line": 0, "date": 0},
        "No column with an amount was found in this file.",
    ),
    "words.csv": (
        b"When,Sum\nsoon,much\n",
        {"header_line": 0, "date": 0, "amount": 1},
        "No line of this file has both a date and an amount that can be read.",
    ),
    "chatter.csv": (b"Chatter,Value\nhello,1\n", "I cannot tell.", UNUSABLE),
    "wrong-shape.csv": (b"Shape,Value\nhello,1\n", {"date": "the first column"}, UNUSABLE),
}


def test_a_file_that_cannot_be_read_ends_with_a_reason(start, sign_in, work, model, read_files):
    for name, (content, reply, _) in UNREADABLE.items():
        if reply is not None:
            model.says(content.decode().split(",")[0], reply)
    app = sign_in(start())
    work(**model.settings)
    for name, (content, _, _) in UNREADABLE.items():
        upload(app, name, content)

    files = read_files(app)
    assert {name: (item["stage"], item["reason"]) for name, item in files.items()} == {
        name: ("failed", reason) for name, (_, _, reason) in UNREADABLE.items()
    }
    assert app.get("/source-rows").json() == {"items": []}
    assert app.get("/file-headers").json() == {"items": []}


def test_without_a_model_a_file_says_so(start, sign_in, work, read_files):
    app = sign_in(start())
    work()
    upload(app, "bank.csv", BANK)
    picture = io.BytesIO()
    Image.new("RGB", (20, 20), "white").save(picture, "PNG")
    upload(app, "photo.png", picture.getvalue())

    files = read_files(app)
    reason = "This file needs an AI model to be read, and none is set up."
    assert {name: (item["stage"], item["reason"]) for name, item in files.items()} == {
        "bank.csv": ("failed", reason),
        "photo.png": ("failed", reason),
    }


def test_an_upload_with_the_job_queue_down_records_nothing(start, sign_in):
    app = sign_in(start(PREFECT_API_URL="http://127.0.0.1:1/api"))
    refused = app.post("/files", files={"file": ("bank.csv", BANK)})
    assert (refused.status_code, refused.json()["error_id"]) == (503, "service_unavailable")
    assert app.get("/files").json() == {"items": []}


def test_the_worker_of_the_stack_takes_the_jobs_of_a_server_on_it(stack, start, tmp_path):
    """The `worker` service of docker-compose.yml, on the database, bucket and queue of `make run`."""
    env = {**stack, "S3_BUCKET": "wealth-book"}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True, timeout=120)
    S3.from_env(env).ensure_bucket()
    app = start(DATABASE_URL=env["DATABASE_URL"], S3_BUCKET="wealth-book", JOBS_QUEUE="", REGISTRATION_OPEN="true")
    email = f"{uuid.uuid4().hex}@example.com"
    reg = app.post("/auth/register", json={"email": email, "password": PASSWORD, "display_name": "Worker Test"})
    assert reg.status_code == 201, reg.text
    token = app.post("/auth/bearer/login", data={"username": email, "password": PASSWORD}).json()["access_token"]
    app.headers["Authorization"] = f"Bearer {token}"
    upload(app, "bank.csv", BANK)

    deadline = time.monotonic() + 90
    while (item := app.get("/files").json()["items"][0])["stage"] not in ("read", "failed"):
        assert time.monotonic() < deadline, item
        time.sleep(0.5)
    # CI gives the container no model. With one in the shell of `make up`, it reads the file.
    assert item["reason"] in (None, "This file needs an AI model to be read, and none is set up."), item


def test_two_accounts_of_one_export_do_not_mix_and_no_whole_number_is_kept(start, sign_in, work, model, read_files):
    model.says("CARD BILL", TWO_LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload(app, "two.csv", TWO)
    assert read_files(app)["two.csv"]["stage"] == "read"

    assert rows_by_account(app) == {
        ("two.csv", "0123"): [
            ("2026-11-01", "in", "1000.0000", "SGD", "SALARY", None),
            ("2026-11-03", "out", "300.0000", "SGD", "TO 0987", None),
        ],
        ("two.csv", "0987"): [("2026-11-02", "out", "20.0000", "SGD", "CARD BILL", None)],
    }
    assert headers_of(app) == {"two.csv": [("0123", None, False, []), ("0987", None, False, [])]}
    rows = app.get("/source-rows").json()["items"]
    assert [row["cells"][1] for row in rows] == ["0123", "0987", "0123"]
    kept = app.get("/source-rows").text + app.get("/file-headers").text
    assert "210-55" not in kept


# The days of the file stand in one cell above the table, and the balance that it ends with below it.
RANGED = (
    "起止日期,2026-11-01 至 2026-11-30\n"
    "期初余额,200.00\n"
    "交易日期,摘要,收入,支出,余额\n"
    "2026-11-03,午餐,,50.00,150.00\n"
    "期末余额,150.00\n"
).encode()
RANGED_LAYOUT = {
    "header_line": 2,
    "date": 0,
    "description": [1],
    "credit": 2,
    "debit": 3,
    "balance": 4,
    "currency": "CNY",
    "balances": [
        {"kind": "opening", "cell": [1, 1], "date_cell": [0, 1]},
        {"kind": "closing", "cell": [4, 1], "date_cell": [0, 1]},
    ],
}


def test_a_range_of_days_ends_the_period_and_a_footer_is_no_transaction(start, sign_in, work, model, read_files):
    model.says("起止日期", RANGED_LAYOUT)
    work(**model.settings)
    app = sign_in(start())
    file_id = upload(app, "ranged.csv", RANGED)
    assert read_files(app)["ranged.csv"]["rows"] == 1

    (header,) = app.get("/file-headers").json()["items"]
    assert (header["start"], header["end"]) == ("2026-11-01", "2026-11-30")
    assert [(of["kind"], of["on"]) for of in header["balances"]] == [
        ("closing", "2026-11-30"),
        ("opening", "2026-11-01"),
    ]
    rows = app.get("/source-rows").json()["items"]
    assert [(row["date"], row["transaction"]) for row in rows] == [("2026-11-03", True), (None, False)]
    (attempt,) = app.get(f"/files/{file_id}/readings").json()["items"]
    assert attempt["rows"] == 1
