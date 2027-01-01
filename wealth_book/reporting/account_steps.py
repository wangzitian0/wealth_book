"""How a line of the balance sheet comes to be, from what it was the day before a period to what it is at its end.

The steps add up to the total by construction: what was there before, each entry at the rate of its day (what no record
says at that of the end, as in the income statement), then what changed the value of what is there with no entry
(`revaluation`: securities and typed values) and what the rates did to money (`rates`)."""

from collections.abc import Mapping
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import book, ledger, pricing
from wealth_book.ledger import SECURITIES, AccountType, Nature
from wealth_book.platform.errors import NotFound
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import ZERO, Books, closing
from wealth_book.reporting.unexplained import of_securities, on_statement
from wealth_book.reporting.unstated import UNSTATED

_ONE_DAY = timedelta(days=1)
_VALUED = (*SECURITIES, Nature.RESTRICTED_COMPENSATION)
_SHEET = (AccountType.ASSET, AccountType.LIABILITY)
Key = tuple[UUID, str]  # an account and a currency


def members(books: Books, account_id: UUID, holder_of: Mapping[UUID, UUID]) -> set[UUID]:
    """The accounts of a line: that of the id, the balances of the number where the id is that of a number, and what a
    person put under any of them."""
    found = {account_id} | {key for key, holder in holder_of.items() if holder == account_id}
    while under := {of.id for of in books.accounts.values() if of.parent_id in found} - found:
        found |= under
    return found


def _alone(books: Books, line: dict) -> tuple | None:
    """Of a typed value that no account of the books holds: its kind and name, the same from one value to the next."""
    value = line.get("typed")
    return (value.kind, value.name) if value and line["account_id"] not in books.accounts else None


def _lines(books: Books, sheet: dict, wanted: set[UUID], typed: set[tuple]) -> dict[Key, dict]:
    """By account and currency: what the sheet has of the wanted, its lines added up."""
    found: dict[Key, dict] = {}
    for line in (*sheet["assets"], *sheet["liabilities"]):
        value, alone = line.get("typed"), _alone(books, line)
        if line["account_id"] not in wanted and alone not in typed:
            continue
        key = alone or line["account_id"]
        of = found.setdefault(
            (key, line["source_currency"]),
            {"amount": ZERO, "native": ZERO, "name": line["name"], "id": line["account_id"], "valued": False},
        )
        of["amount"] += line["amount"]
        of["native"] += line["native_amount"]
        of["valued"] |= bool(value or line.get("holdings") or line["nature"] in _VALUED)
    return found


def _rate(books: Books, currency: str, day: date) -> tuple[Decimal | None, date | None]:
    if currency == books.base:
        return None, None
    found = pricing.close_before(books.rates.get(currency), day)
    return (None, None) if found is None else (found[1], found[0])


def account_statement(
    books: Books,
    account_id: UUID,
    start: date,
    end: date,
    balances: Mapping[UUID, book.Balance],
) -> dict:
    """Each step carries `source`, the id of what it is from, for the caller to name the file."""
    since = start - _ONE_DAY if start > date.min else start
    holder_of = {key: of.holder_id for key, of in balances.items()}
    wanted = members(books, account_id, holder_of)
    sheet, before = balance_sheet(books, end), balance_sheet(books, since)
    every = [*sheet["assets"], *sheet["liabilities"], *before["assets"], *before["liabilities"]]
    typed = {alone for line in every if line["account_id"] in wanted and (alone := _alone(books, line))}
    own = books.accounts.get(account_id)
    numbered = any(holder == account_id for holder in holder_of.values())
    if not typed and not numbered and (own is None or own.type not in _SHEET):
        raise NotFound("The balance sheet has no line of an account with this id")
    now, was = _lines(books, sheet, wanted, typed), _lines(books, before, wanted, typed)

    steps: list[dict] = []

    def step(kind: str, key: Key, day: date, memo: str, native: Decimal, amount: Decimal, **of) -> None:
        currency = key[1]
        rate, rate_day = _rate(books, currency, day)
        steps.append(
            {
                "kind": kind,
                "account_id": key[0] if isinstance(key[0], UUID) else (now | was)[key]["id"],
                "day": day,
                "memo": memo,
                "source_currency": currency,
                "native_amount": native,
                "amount": amount,
                "rate": rate,
                "rate_day": rate_day,
                "transaction_id": None,
                "source": None,
            }
            | of
        )

    for key, of in sorted(was.items(), key=lambda each: (each[1]["name"], each[0][1])):
        if not of["native"] and not of["amount"]:
            continue
        statements = balances[key[0]].statements if key[0] in balances else ()
        shown = [each for each in statements if each.end and each.end <= since]
        carried = statements and all(each.end and each.end < start for each in statements)
        printed = shown[0] if shown else (statements[-1] if statements else None)
        step(
            "carried" if carried else "opening",
            key,
            since,
            f"Carried from {shown[0].end.isoformat()}" if carried else "Balance before the period",
            of["native"],
            of["amount"],
            source=printed.file_id if printed else None,
        )

    accounts = {key for key in {*now, *was} if isinstance(key[0], UUID)}
    for entry in books.entries:
        if not start <= entry.day <= end:
            continue
        added: dict[Key, Decimal] = {}
        booked: dict[Key, Decimal] = {}
        for line in entry.lines:
            key = (line.account_id, line.currency)
            if line.account_id not in wanted or key not in accounts:
                continue
            side = ledger.sign(line, books.accounts[line.account_id].type)
            added[key] = added.get(key, ZERO) + side * line.amount
            booked[key] = booked.get(key, ZERO) + side * (ledger.base_amount(line, books.base) or ZERO)
        others = [books.accounts[line.account_id] for line in entry.lines if line.account_id not in wanted]
        for key, native in added.items():
            amount = booked[key]
            if entry.source_id == UNSTATED:
                kind = "unstated"
            elif any(of.nature is Nature.OPENING for of in others):
                kind = "opening"
            elif any(of.nature is Nature.UNEXPLAINED for of in others):
                kind = "statement_gap" if on_statement(books, entry) else "unexplained"
                amount = closing(books, native, key[1], end)
            else:
                kind = "movement"
            step(
                kind,
                key,
                entry.day,
                entry.memo,
                native,
                amount,
                transaction_id=None if kind in ("opening", "unstated") else entry.id,
                source=None if kind == "unstated" else entry.source_id,
            )
    for of in of_securities(books, end):
        if start <= of.day and of.account_id in wanted and (of.account_id, of.currency) in accounts:
            amount = closing(books, of.amount, of.currency, end)
            key = (of.account_id, of.currency)
            step("unexplained", key, of.day, "Units that no record paid for", of.amount, amount)
    steps.sort(key=lambda of: (of["day"], of["kind"] != "opening"))

    parts = []
    for key in sorted({*now, *was}, key=lambda each: ((now | was)[each]["name"], each[1])):
        of = (now | was)[key]
        held = now.get(key, {"amount": ZERO, "native": ZERO})
        mine = [each for each in steps if (each["account_id"], each["source_currency"]) == (of["id"], key[1])]
        native = held["native"] - sum((each["native_amount"] for each in mine), ZERO)
        rest = held["amount"] - sum((each["amount"] for each in mine), ZERO)
        if native:  # of a list of holdings or a typed value
            worth = closing(books, native, key[1], end)
            step("revaluation", key, end, "What it is worth changed", native, worth)
            rest -= worth
        if rest:
            kind = "revaluation" if of["valued"] else "rates"
            step(kind, key, end, "What the rates did" if kind == "rates" else "What it is worth changed", ZERO, rest)
        statements = balances[key[0]].statements if key[0] in balances else ()
        parts.append(
            {
                "account_id": of["id"],
                "name": of["name"],
                "source_currency": key[1],
                "native_amount": held["native"],
                "amount": held["amount"],
                "written_as": list(dict.fromkeys(each.name for each in statements if each.name)),
            }
        )
    name = own.name if own else next((of["name"] for of in parts), "")
    return {
        "account_id": account_id,
        "name": name,
        "currency": books.base,
        "start_date": start,
        "end_date": end,
        "total": sum((of["amount"] for of in parts), ZERO),
        "parts": parts,
        "steps": steps,
        "members": wanted,
    }
