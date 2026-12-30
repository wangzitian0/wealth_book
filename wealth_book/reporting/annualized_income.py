"""The income of the 365 days up to a day, with what of it is salary, bonus and dividends, and the stock and options
that a person typed as not yet theirs to sell."""

from datetime import date, timedelta

from wealth_book import book, ledger, pricing
from wealth_book.reporting.books import ZERO, Books, average, closing, line, missing_rates, rated, sums, unrated

_STOCK = (pricing.Kind.ESOP, pricing.Kind.RSU, pricing.Kind.STOCK_OPTIONS)
NOT_ADVICE = "Personal management report only; not tax advice."
# Whether the balance sheet beside the schedule has the restricted holdings.
INCLUDED = "Restricted holdings are in net assets; net assets without restricted leaves them out."
LEFT_OUT = "The restricted holdings listed here are not in the balance sheet of this package."


def _part(account: ledger.Account, category: str | None) -> str | None:
    """Which part of the income an account is: by its name, else what a payment of an investment is."""
    name = account.name.casefold()
    for word, part in (("salary", "salary"), ("payroll", "salary"), ("bonus", "bonus"), ("dividend", "dividend")):
        if word in name:
            return part
    paid = category == book.Category.INVESTMENT_INCOME.value and "capital gains" not in name
    return "dividend" if paid else None


def annualized_income(books: Books, day: date, include_restricted: bool) -> dict:
    """The income of the 365 days that end with a day, each currency at its mean rate of them."""
    start = day - timedelta(days=364)
    held = [entry for entry in books.entries if start <= entry.day <= day]
    missing = unrated(books, held)
    parts = dict.fromkeys(("salary", "bonus", "dividend", "total"), ZERO)
    traced = []  # each account's part of the income, with its entries: for the appendix of a package
    for (account_id, currency), of in sums(books, held).items():
        account = books.accounts[account_id]
        if account.type is not ledger.AccountType.INCOME or currency in missing:
            continue
        amount = average(books, of.native, currency, start, day)[0]
        parts["total"] += amount
        traced.append(line(account, currency, amount, of))
        if part := _part(account, of.category):
            parts[part] += amount

    restricted, restricted_total = [], ZERO
    for of in pricing.latest_valuations(books.valuations, day):
        if of.kind not in _STOCK or not of.value:  # a value of zero: it is gone
            continue
        amount = closing(books, of.value, of.currency, day) if rated(books, of.currency, day) else None
        if amount is None:
            missing.add(of.currency)
        else:
            restricted_total += amount
        restricted.append(
            {
                "name": of.name,
                "kind": of.kind,
                "label": pricing.KINDS[of.kind].label,
                "currency": of.currency,
                "value": of.value,
                "amount": amount,
                "basis": of.basis,
                "note": of.note,
                "typed": of,
            }
        )
    return {
        "start_date": start,
        "end_date": day,
        "currency": books.base,
        **parts,
        "restricted": restricted,
        "restricted_total": restricted_total,
        "traced": traced,
        "fx_warnings": missing_rates(books, missing),
        "notes": [NOT_ADVICE, INCLUDED if include_restricted else LEFT_OUT],
    }
