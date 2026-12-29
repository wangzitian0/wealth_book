"""A person types what was bought, uploads what is held and the bank's dividend, and reads how the investment did.
Every name, symbol and number is invented. The expected figures are the arithmetic of what follows:

- 10 units bought for 1000 on 2025-01-01 and 10 more for 1100 on 2025-10-01; a dividend of 30 on 2025-09-01.
- 10 units worth 1050 on 2025-04-01, and 20 worth 2400 on 2026-01-01.
- XIRR: -1000 +30 -1100 +2400 are worth nothing together at 26.53% a year.
- From 2025-04-01: (2400 - 1050 - (1100 - 30)) / 1050 = 26.67%.
- Dividend yield: 30 / 2400 = 1.25%.
"""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_holdings import EXPORT as HOLDINGS
from test_reports import LAYOUT
from test_trades import trade

BANK = (
    b"Everyday account of,555-000-111\n"
    b"From,2025-09-01,To,2025-09-30,Opening,5000.00,Closing,5030.00\n"
    b"Date,Details,Amount\n"
    b"2025-09-01,DIVIDEND QZK,30.00\n"
)


def held(day: str, units: int, price: str, value: str) -> bytes:
    return (
        f"Holdings of,555-000-4444,As of,{day}\n"
        "Symbol,Name,Units,Price,Market Value,Currency\n"
        f"QZK,Quartz Kite Fund,{units},{price},{value},SGD\n"
    ).encode()


def performance(app, start: str = "2025-04-01", end: str = "2026-01-01") -> tuple[list, list[str]]:
    found = report(app, "performance", start_date=start, end_date=end)
    names = ("xirr", "time_weighted_return", "dividend_yield")
    return [None if found[name] is None else Decimal(found[name]) for name in names], found["notes"]


@pytest.mark.uc("UC-39")
def test_the_trades_the_dividends_and_the_holdings_say_how_an_investment_did(start, sign_in, work, model, read_files):
    model.judges = lambda payers: [{"index": of["index"], "category": "INVESTMENT_INCOME", "why": "x"} for of in payers]
    model.says("Holdings of", HOLDINGS)
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    for name, content in (
        ("april.csv", held("2025-04-01", 10, "105.00", "1050.00")),
        ("january.csv", held("2026-01-01", 20, "120.00", "2400.00")),
        ("bank.csv", BANK),
    ):
        upload(app, name, content)
        read_files(app)
    booked(app)

    figures, notes = performance(app)
    assert figures == [None, None, Decimal("1.25")]
    assert notes[-1] == "A return needs the trades that bought what is held."

    # One of the two purchases: the lists hold more than was bought, and no return is made up of that.
    trade(app, "QZK", "BUY", "2025-01-01", "10", "100")
    figures, notes = performance(app)
    assert figures == [None, None, Decimal("1.25")]
    assert notes == ["On 2026-01-01 the holdings lists and the typed trades do not have the same units of QZK."]

    second = trade(app, "QZK", "BUY", "2025-10-01", "10", "110")
    figures, notes = performance(app)
    assert (figures, notes) == ([Decimal("26.53"), Decimal("26.67"), Decimal("1.25")], [])
    found = report(app, "performance", start_date="2025-04-01", end_date="2026-01-01")
    assert [Decimal(found[name]) for name in ("value_at_start", "value", "bought", "sold", "dividends")] == [
        1050,
        2400,
        1100,
        0,
        30,
    ]

    # A period that begins before anything is listed has no return of its own; the yearly rate of all still holds.
    figures, notes = performance(app, start="2024-12-31")
    assert figures == [Decimal("26.53"), None, Decimal("1.25")]
    assert notes == ["The return of the period needs holdings on 2024-12-31."]

    assert app.delete(f"/trades/{second}").status_code == 204
    assert performance(app)[0] == [None, None, Decimal("1.25")]
