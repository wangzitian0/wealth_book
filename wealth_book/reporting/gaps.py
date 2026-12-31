"""The months that no statement holds, a card for each stretch of them of an account number, with what of the balance
before and after it no record says (`unsaid`): the unexplained of days that no file covers, of the income statement, cut
by stretch. A statement that does not add up is no missing statement, so it is on no card."""

from calendar import monthrange
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import book
from wealth_book.ledger import AccountType
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import ZERO, Books, closing
from wealth_book.reporting.unexplained import Found
from wealth_book.reporting.unsaid import found_in

_ONE_DAY = timedelta(days=1)


def _number(month: str) -> int:
    return int(month[:4]) * 12 + int(month[5:]) - 1


def _month(number: int) -> str:
    return f"{number // 12}-{number % 12 + 1:02d}"


def _runs(months: set[str]) -> list[list[str]]:
    found: list[list[str]] = []
    for month in sorted(months):
        if found and _number(month) == _number(found[-1][-1]) + 1:
            found[-1].append(month)
        else:
            found.append([month])
    return found


def _months_of(of: Found) -> set[str]:
    return set(of.months) or {f"{of.day:%Y-%m}"}


def _lacked(of: book.Coverage, start: date, end: date, today: date) -> set[str]:
    """The months of the period that are over and that no file of the account holds, while it is expected."""
    found = set()
    for number in range(_number(f"{start:%Y-%m}"), _number(f"{end:%Y-%m}") + 1):
        month = _month(number)
        last = date(number // 12, number % 12 + 1, monthrange(number // 12, number % 12 + 1)[1])
        if last < today and month not in of.months and not (of.ended and month > f"{of.ended:%Y-%m}"):
            found.add(month)
    return found


def _balances(sheet: dict) -> dict[tuple[UUID, str], Decimal]:
    found: defaultdict[tuple[UUID, str], Decimal] = defaultdict(Decimal)
    for line in (*sheet["assets"], *sheet["liabilities"]):
        found[line["account_id"], line["source_currency"]] += line["native_amount"]
    return found


def gaps(
    books: Books,
    user_id: UUID,
    start: date,
    end: date,
    today: date,
    covered: Sequence[book.Coverage],
    holder_of: Mapping[UUID, UUID],
) -> dict:
    held = [entry for entry in books.entries if start <= entry.day <= end]
    unsaid = [of for of, on_statement in found_in(books, user_id, held, start, end) if not on_statement]
    coverage = {of.account_id: of for of in covered}
    months: defaultdict[UUID, set[str]] = defaultdict(set)  # by account number
    for of in covered:
        months[holder_of.get(of.account_id, of.account_id)] |= _lacked(of, start, end, today)
    for of in unsaid:
        months[holder_of.get(of.account_id, of.account_id)] |= _months_of(of)
    accounts = {*coverage, *(of.account_id for of in unsaid)}

    sheets: dict[date, dict] = {}

    def held_at(day: date, key: tuple[UUID, str]) -> Decimal:
        if day not in sheets:
            sheets[day] = _balances(balance_sheet(books, day))
        return sheets[day].get(key, ZERO)

    cards = []
    # What the statement says of one account is one figure at the rate of the end. It is cut so that the cards add up
    # to it: each takes what its part adds to the running sum.
    running: defaultdict[tuple[UUID, str], Decimal] = defaultdict(Decimal)
    for holder, lacked in sorted(months.items(), key=lambda of: str(of[0])):
        mine = sorted((key for key in accounts if holder_of.get(key, key) == holder), key=lambda key: str(key))
        for run in _runs(lacked):
            first = date(int(run[0][:4]), int(run[0][5:]), 1)
            year, month = int(run[-1][:4]), int(run[-1][5:])
            last = date(year, month, monthrange(year, month)[1])
            parts = []
            for account_id in mine:
                of_run = [of for of in unsaid if of.account_id == account_id and _months_of(of) <= set(run)]
                seen = coverage.get(account_id)
                currencies = {of.currency for of in of_run} | ({seen.currency} if seen else set())
                for currency in sorted(currencies):
                    key = account_id, currency
                    here = [of for of in of_run if of.currency == currency]
                    had = seen is None or (bool(seen.months) and seen.months[0] < run[0])
                    has = bool(here) or (seen is not None and bool(seen.months) and seen.months[-1] > run[-1])
                    # A file that opens after the stretch dates what is unexplained in it: that day is after `last`.
                    later = sum((of.amount for of in here if of.day > last), ZERO)
                    native = sum((of.amount for of in here), ZERO) if had and has else None
                    amount = None
                    if native is not None:
                        was = closing(books, running[key], currency, end)
                        running[key] += native
                        amount = closing(books, running[key], currency, end) - was
                    before = held_at(first - _ONE_DAY, key) if had else None
                    after = None
                    if has:
                        sign = -1 if books.accounts[account_id].type is AccountType.LIABILITY else 1
                        after = held_at(last, key) + sign * later
                    parts.append(
                        {
                            "account_id": account_id,
                            "name": books.accounts[account_id].name,
                            "source_currency": currency,
                            "balance_before": before,
                            "balance_after": after,
                            "native_amount": native,
                            "amount": amount,
                        }
                    )
            if not parts:
                continue
            named = next((coverage[of] for of in mine if of in coverage), None)
            known = [of["amount"] for of in parts if of["amount"] is not None]
            cards.append(
                {
                    "name": books.accounts[mine[0]].name,
                    "institution": named.institution if named else None,
                    "number_ending": named.number_ending if named else None,
                    "months": run,
                    "parts": parts,
                    "amount": sum(known, ZERO) if known else None,
                }
            )
    cards.sort(key=lambda of: (of["amount"] is None, -abs(of["amount"] or ZERO), of["name"], of["months"]))
    return {
        "currency": books.base,
        "total": sum((abs(of["amount"]) for of in cards if of["amount"] is not None), ZERO),
        "items": cards,
    }
