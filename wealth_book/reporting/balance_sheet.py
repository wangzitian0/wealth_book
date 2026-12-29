"""Assets, liabilities and equity at the end of a day.

What is held and owed is taken at the rate of that day. Equity is taken at the rate of the day it was booked, and net
income at the mean rate since the books began. What the three rates differ by is said on two lines of its own. What
the securities that are held are worth above what was paid for them is a third (`holdings`), so
assets = liabilities + equity + net income + unrealized FX + translation adjustment + investment gain.
"""

from datetime import date

from wealth_book.ledger import AccountType, Nature
from wealth_book.reporting.books import ZERO, Books, average, by_name, closing, line, missing_rates, sums, unrated
from wealth_book.reporting.holdings import valuation

_OWN = (Nature.BANK, Nature.CARD)


def balance_sheet(books: Books, day: date) -> dict:
    held = [entry for entry in books.entries if entry.day <= day]
    securities = valuation(books, day)
    missing = unrated(books, held) | securities.missing
    first = min((entry.day for entry in held), default=day)
    lines: dict[AccountType, list[dict]] = {AccountType.ASSET: [], AccountType.LIABILITY: [], AccountType.EQUITY: []}
    unrealized = income_booked = net_income = ZERO
    found = sums(books, held)
    paid = ZERO  # what the lists take the place of, as it was booked
    for key, of in securities.replaced.items():
        found[key].native -= of.native
        found[key].booked -= of.booked
        gone = {entry.id for entry, _ in of.entries}
        found[key].entries = [each for each in found[key].entries if each[0].id not in gone]
        paid += of.booked
    for (account_id, currency), of in found.items():
        account = books.accounts[account_id]
        rated = currency not in missing
        if account.type not in lines:  # income and expense
            if rated:
                side = 1 if account.type is AccountType.INCOME else -1
                income_booked += side * of.booked
                net_income += side * average(books, of.native, currency, first, day)[0]
            continue
        if not rated:
            amount = ZERO
        elif account.type is AccountType.EQUITY:
            amount = of.booked
        else:
            amount = closing(books, of.native, currency, day)
            unrealized += (amount - of.booked) * (1 if account.type is AccountType.ASSET else -1)
        if account.nature in _OWN or of.native or amount:
            lines[account.type].append(line(account, currency, amount, of))
    lines[AccountType.ASSET] += securities.lines
    investment = sum((each["amount"] for each in securities.lines), ZERO) - paid
    assets, liabilities, equity = (sum((each["amount"] for each in of), ZERO) for of in lines.values())
    translation = income_booked - net_income
    difference = assets - (liabilities + equity + net_income + unrealized + translation + investment)
    return {
        "as_of_date": day,
        "currency": books.base,
        "assets": by_name(lines[AccountType.ASSET]),
        "liabilities": by_name(lines[AccountType.LIABILITY]),
        "equity": by_name(lines[AccountType.EQUITY]),
        "total_assets": assets,
        "total_liabilities": liabilities,
        "total_equity": equity,
        "net_assets": assets - liabilities,
        "net_income": net_income,
        "unrealized_fx_gain_loss": unrealized,
        "cta_adjustment": translation,
        "investment_gain_loss": investment,
        "fx_warnings": missing_rates(books, missing),
        "equation_delta": difference,
        "is_balanced": difference == 0,
    }
