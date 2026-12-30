"""What a security review did to the app, as journeys: it may not work again. Every name and number is invented."""

import hashlib
import io
import time
import zlib
from concurrent.futures import ThreadPoolExecutor

import httpx
from conftest import PASSWORD
from PIL import Image
from test_csv import upload

OWNER = {"email": "owner@example.com", "password": PASSWORD, "display_name": "Owner"}
WRONG = {"username": OWNER["email"], "password": "not the password"}
LAYOUT = {
    "header_line": 0,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "in",
    "account_column": 3,
    "currency_column": 4,
    "currencies": {"SGD": "SGD", "USD": "USD"},
}


def csv_of(*lines: str) -> bytes:
    return "\n".join(["date,description,amount,account,currency", *lines, ""]).encode()


def booked(app, timeout: float = 90) -> dict[str, tuple]:
    """Wait until the books have taken in every file, a failed one too. Stage and reason by name."""
    deadline = time.monotonic() + timeout
    while True:
        items = app.get("/files").json()["items"]
        if all(item["booked"] for item in items):
            return {item["name"]: (item["stage"], item["reason"]) for item in items}
        assert time.monotonic() < deadline, f"not in the books in {timeout} s: {items}"
        time.sleep(0.2)


def test_only_one_of_many_registrations_at_once_opens_an_empty_app(start):
    app = start()

    def register(number: int) -> int:
        body = {**OWNER, "email": f"racer{number}@example.com"}
        return httpx.post(f"{app.base_url}/auth/register", json=body, trust_env=False, timeout=30).status_code

    with ThreadPoolExecutor(8) as together:
        assert sorted(together.map(register, range(8))) == [201] + [403] * 7


def test_a_stranger_cannot_lock_the_owner_out_and_no_header_starts_the_count_again(start):
    app = start()
    assert app.post("/auth/register", json=OWNER).status_code == 201
    # Behind the web server a stranger and the owner have one address.
    stranger = {"username": "stranger@example.com", "password": "not the password"}
    assert [app.post("/auth/login", data=stranger).status_code for _ in range(6)] == [400] * 5 + [429]
    assert app.post("/auth/login", data={"username": OWNER["email"], "password": PASSWORD}).status_code == 204

    def forwarded(number: int) -> dict[str, str]:
        return {"X-Forwarded-For": f"203.0.113.{number}", "CF-Connecting-IP": f"198.51.100.{number}"}

    codes = [app.post("/auth/login", data=WRONG, headers=forwarded(n)).status_code for n in range(6)]
    assert codes == [400] * 5 + [429]
    again = {"username": "OWNER@Example.com", "password": "not the password"}
    assert app.post("/auth/login", data=again, headers=forwarded(9)).status_code == 429


def test_the_eleventh_registration_of_ten_minutes_waits(start):
    app = start()
    answers = [
        app.post(
            "/auth/register",
            json={**OWNER, "email": f"user{number}@example.com"},
            headers={"X-Forwarded-For": f"203.0.113.{number}"},
        )
        for number in range(11)
    ]
    assert [answer.status_code for answer in answers] == [201] + [403] * 9 + [429]
    assert 590 < int(answers[-1].headers["retry-after"]) <= 600


def test_a_day_of_an_implausible_year_reaches_no_book(start, sign_in, work, model, rates):
    model.says("EXAMPLE SHOP", LAYOUT)
    far = {"description": "FAR SHOP", "amount": "5.00", "direction": "OUT"}
    model.sees = lambda pictures: {
        "period_start": "0001-01-01",
        "period_end": "9999-12-31",
        "accounts": [
            {
                "account_number": "000033334444",
                "currency": "SGD",
                "opening_balance": "100.00",
                "closing_balance": "95.00",
                "transactions": [
                    {**far, "date": "9999-12-31"},
                    {**far, "date": "0001-01-01", "currency": "USD"},
                    {**far, "date": "2026-02-10", "description": "NEAR SHOP"},
                ],
            }
        ],
    }
    rates.closes["USDSGD"] = "1.35"
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload(app, "good.csv", csv_of("2026-01-05,EXAMPLE SHOP,-10.00,000011112222,SGD"))
    upload(
        app,
        "far.csv",
        csv_of(
            "9999-12-31,EXAMPLE SHOP,-10.00,000011112222,SGD",
            "9999-12-31,EXAMPLE SHOP,10.00,000011112222,USD",
            "0001-01-01,TRANSFER,-10.00,000011112222,SGD",
            "2026-01-20,EXAMPLE SHOP,-11.00,000011112222,SGD",
        ),
    )
    picture = io.BytesIO()
    Image.new("RGB", (20, 20), "white").save(picture, "PNG")
    upload(app, "far.png", picture.getvalue())
    assert {stage for stage, _ in booked(app).values()} == {"read"}
    later = ("2026-02-05,EXAMPLE SHOP,-12.00,000011112222,SGD", "2026-02-06,EXAMPLE SHOP,-3.00,000011112222,USD")
    upload(app, "later.csv", csv_of(*later))
    assert {stage for stage, _ in booked(app).values()} == {"read"}

    entries = app.get("/journal-entries").json()["items"]
    assert {entry["day"] for entry in entries} == {
        "2026-01-05",
        "2026-01-20",
        "2026-02-05",
        "2026-02-06",
        "2026-02-10",
    }
    assert app.patch("/settings", json={"base_currency": "SGD"}).status_code == 200
    for day in ("9999-12-31", "0001-01-01"):
        for path, params in (
            ("/accounts", {"as_of": day}),
            ("/reports/balance-sheet", {"as_of_date": day}),
            ("/reports/income-statement", {"start_date": day, "end_date": day}),
            ("/reports/cash-flow", {"start_date": day, "end_date": day}),
            ("/reports/income-statement", {"start_date": "0001-01-01", "end_date": day}),
            ("/reports/cash-flow", {"start_date": "0001-01-01", "end_date": day}),
            ("/reports/holdings", {"as_of_date": day}),
        ):
            answer = app.get(path, params=params)
            assert answer.status_code == 200, (path, params, answer.text)


def test_long_cells_and_many_numbers_hold_nothing_up(start, sign_in, work, model):
    model.says("EXAMPLE SHOP", LAYOUT)
    model.judges = lambda payers: [{"index": p["index"], "category": "OTHER_EXPENSE", "why": "a shop"} for p in payers]
    app = sign_in(start())
    work(**model.settings)
    letters = "".join(hashlib.sha256(str(n).encode()).hexdigest() for n in range(200))
    name = letters.translate(str.maketrans("0123456789", "ghijklmnop"))  # one word that does not pack into an index
    lines = [f"2026-01-05,EXAMPLE SHOP,-1.00,{10_000_000 + number},SGD" for number in range(2_000)]
    lines.append(f'2026-01-06,"{"(" * 100_000}",-1.00,000011112222,SGD')
    lines.append(f"2026-01-07,EXAMPLE SHOP,-1.00,{'*a' * 50_000},SGD")
    lines.append(f"2026-01-08,{name},-1.00,000011112222,SGD")
    upload(app, "long.csv", csv_of(*lines))
    assert booked(app) == {"long.csv": ("read", None)}
    assert max(len(question) for question in model.questions) < 20_000
    assert app.patch("/settings", json={"base_currency": "SGD"}, timeout=20).status_code == 200


def test_a_write_by_cookie_from_another_site_is_refused(start):
    from http.cookies import SimpleCookie

    app = start()
    assert app.post("/auth/register", json=OWNER).status_code == 201
    cookie_login = app.post("/auth/login", data={"username": OWNER["email"], "password": PASSWORD})
    assert cookie_login.status_code == 204
    parsed = SimpleCookie()
    parsed.load(cookie_login.headers["set-cookie"])
    cookie = {"wealth_book_token": parsed["wealth_book_token"].value}
    token = app.post("/auth/bearer/login", data={"username": OWNER["email"], "password": PASSWORD}).json()[
        "access_token"
    ]
    file = {"file": ("statement.csv", b"date,amount\n")}
    for headers in (
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
        {"Origin": "https://evil.example.com"},
        {"Origin": "null"},
        {"Origin": "https://books.example.com", "X-Forwarded-Host": "books.example.com"},
    ):
        for method, path, body in (
            ("POST", "/files", {"files": file}),
            ("PATCH", "/settings", {"json": {"base_currency": "EUR"}}),
            ("PUT", "/exchange-rates", {"json": {"currency": "USD", "day": "2026-01-01", "rate": "2"}}),
            ("PUT", "/prices", {"json": {"symbol": "QZX", "currency": "USD", "day": "2026-01-01", "price": "2"}}),
        ):
            refused = app.request(method, path, headers=headers, cookies=cookie, **body)
            assert (refused.status_code, refused.json()["error_id"]) == (403, "forbidden"), (headers, path)
    assert app.get("/files", headers={"Origin": "https://evil.example.com"}, cookies=cookie).json() == {"items": []}
    assert app.get("/settings", cookies=cookie).json()["base_currency"] == "SGD"

    # Its own pages: straight to the server (Origin matches Host), and through the web proxy (Sec-Fetch-Site: same-origin).
    own = {"Origin": str(app.base_url).rstrip("/")}
    assert app.post("/files", headers=own, cookies=cookie, files=file).status_code == 201
    proxied = {"Sec-Fetch-Site": "same-origin", "Origin": "https://books.example.com"}
    assert app.patch("/settings", headers=proxied, cookies=cookie, json={"base_currency": "USD"}).status_code == 200
    # A token that a program sends itself is no cookie: no page of another site can send it.
    program = {"Origin": "https://evil.example.com", "Authorization": f"Bearer {token}"}
    assert app.patch("/settings", headers=program, json={"base_currency": "SGD"}).status_code == 200


def test_no_whole_account_number_and_no_place_of_a_photo_is_sent_to_the_model(start, sign_in, work, model):
    layout = {**LAYOUT, "date_format": "%Y%m%d%H%M%S", "currency_column": None, "currencies": None, "currency": "SGD"}
    model.says("TRANSFER TO", layout)
    app = sign_in(start())
    work(**model.settings)
    numbers = ("6200 0000 1234 9921", "210-55-000987", "4111111111114242", "88880000111122223333")
    # One row names a number of its own and one of another account. The last line is very long.
    lines = [
        "date,description,amount,account,note",
        f"20261103083000,TRANSFER TO {numbers[1]},-20.00,{numbers[0]},card {numbers[2]}",
        f"20261104090000,SALARY REF{numbers[3]},1000.00,{numbers[0]},6200  0000  1234  9921",
        ",".join(["88880000111122223333 spare"] * 20_000),
    ]
    upload(app, "numbers.csv", "\n".join(lines).encode())

    exif = Image.Exif()
    exif[0x0112] = 6  # held upright: the picture is turned a quarter when it is shown
    exif[0x8825] = {1: "N", 2: (1.0, 17.0, 0.0)}  # where it was taken
    photo = io.BytesIO()
    Image.new("RGB", (40, 20), "white").save(photo, "JPEG", exif=exif, comment=b"invented place")
    upload(app, "photo.jpg", photo.getvalue())
    booked(app)

    assert model.prompts and model.questions and model.pictures
    sent = "".join(model.prompts + model.questions)
    for number in numbers:
        assert number not in sent and number.replace(" ", "").replace("-", "") not in sent
    assert "9921" in sent and "20261103083000" in sent  # the last four and the dates are what the reading needs
    assert max(len(prompt) for prompt in model.prompts) < 100_000
    rows = app.get("/source-rows").json()["items"]
    assert [(row["date"], row["amount"]) for row in rows[:2]] == [
        ("2026-11-03", "20.0000"),
        ("2026-11-04", "1000.0000"),
    ]
    [picture] = model.pictures[0]
    received = Image.open(io.BytesIO(picture))
    assert received.size == (20, 40)
    assert not received.getexif() and "comment" not in received.info
    assert b"invented place" not in picture


def slow_to_draw() -> bytes:
    """A PDF of a few kilobytes: one page that fills a million rectangles."""
    packed = zlib.compressobj(9)
    content = b"".join(packed.compress(b"0 0 612 792 re f\n" * 100_000) for _ in range(10)) + packed.flush()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R>>",
        b"<</Length %d/Filter/FlateDecode>>\nstream\n%s\nendstream" % (len(content), content),
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    trailer = b"trailer\n<</Size 5/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(out)
    return out + b"xref\n0 5\n0000000000 65535 f \n" + table + trailer


def test_a_file_that_takes_too_long_or_has_too_many_lines_fails_and_says_why(start, sign_in, work, model):
    model.says("EXAMPLE SHOP", LAYOUT)
    app = sign_in(start())
    # The limit is far under what the slow file takes to draw, and far over what a small file takes on a busy machine:
    # a job starts its own process, and the machine draws the slow page beside it.
    work(**model.settings, READ_TIME_LIMIT_SECONDS="30")
    upload(app, "slow.pdf", slow_to_draw())
    upload(app, "endless.csv", csv_of(*["2026-01-05,EXAMPLE SHOP,-1.00,000011112222,SGD"] * 50_000))
    upload(app, "good.csv", csv_of("2026-01-05,EXAMPLE SHOP,-10.00,000011112222,SGD"))
    assert booked(app) == {
        "slow.pdf": ("failed", "Reading this file took too long. Split it into smaller files and upload them."),
        "endless.csv": (
            "failed",
            "This file has more than 50000 lines. At most 50000 are read: split it and upload the parts.",
        ),
        "good.csv": ("read", None),
    }


def test_a_zero_byte_and_a_huge_offset_are_refused_and_not_logged(start, sign_in):
    app = sign_in(start(REGISTRATION_OPEN="true"))
    for path, body in (
        ("/auth/register", {"email": "a\0@example.com", "password": PASSWORD, "display_name": "Zero"}),
        ("/auth/register", {"email": "b@example.com", "password": PASSWORD, "display_name": "a\0b"}),
    ):
        assert app.post(path, json=body).status_code == 422, (path, body)
    assert app.post("/auth/login", data={"username": "a\0@example.com", "password": PASSWORD}).status_code == 400
    assert app.patch("/settings", json={"reporting_standard": "a\0b"}).status_code == 422
    for path in ("/files", "/source-rows", "/journal-entries", "/resolutions"):
        assert app.get(path, params={"offset": 10**21}).status_code == 422, path
    body = b'--edge\r\nContent-Disposition: form-data; name="file"; filename="a\x00.csv"\r\n\r\nx\r\n--edge--\r\n'
    named = app.post("/files", content=body, headers={"Content-Type": "multipart/form-data; boundary=edge"})
    assert named.status_code == 422, named.text


def test_a_deployed_app_shows_no_api_docs(start):
    app = start(ENVIRONMENT="production")
    assert [app.get(path).status_code for path in ("/docs", "/redoc", "/openapi.json")] == [404] * 3
