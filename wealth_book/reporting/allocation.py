"""What net worth is made of on a day: the lines of the balance sheet by the class of the thing, whether it can be had,
and the currency that it is in. A liability counts below zero, so the rows add up to net worth. Each thing of a row is
named as the line of the balance sheet that it is, so what is behind it can be asked for there.
"""

from datetime import date

from wealth_book import pricing
from wealth_book.ledger import AccountType, Nature
from wealth_book.money import Ratio
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import ZERO, Books
from wealth_book.reporting.typed_values import excluded, out_of_reach

# The class of an asset account of each nature. Any other asset is "other".
_CLASS_BY_NATURE = {
    Nature.BANK: "cash",
    Nature.IN_TRANSIT: "cash",
    Nature.INVESTMENT: "public_equity",
    Nature.FUND: "public_equity",
    Nature.RESTRICTED_COMPENSATION: "restricted_comp",
    Nature.PROPERTY: "real_estate",
    Nature.INVESTMENT_PROPERTY: "real_estate",
    Nature.RETIREMENT_AND_INSURANCE: "retirement_and_benefit_assets",
}


def _class(line: dict) -> str:
    if "typed" in line:
        return pricing.KINDS[line["typed"].kind].asset_class
    if line["type"] is AccountType.LIABILITY:
        return "liability"
    return "public_equity" if "holdings" in line else _CLASS_BY_NATURE.get(line["nature"], "other")


def _liquidity(line: dict) -> pricing.Liquidity:
    owed = line["type"] is AccountType.LIABILITY
    return line.get("liquidity", pricing.Liquidity.LIABILITY if owed else pricing.Liquidity.LIQUID)


def allocation(books: Books, day: date, include_restricted: bool) -> dict:
    sheet = balance_sheet(books, day)
    assets, liabilities = sheet["assets"], sheet["liabilities"]
    excluded_holdings: list[dict] = []
    if not include_restricted:
        unrated = {warning["base_currency"] for warning in sheet["fx_warnings"]}
        excluded_holdings = excluded(assets, liabilities, unrated)
        held_back, owed_on_it = out_of_reach(assets, liabilities)
        assets = [of for of in assets if of not in held_back]
        liabilities = [of for of in liabilities if of not in owed_on_it]
    total_assets = sum((of["amount"] for of in assets), ZERO)
    total_liabilities = sum((of["amount"] for of in liabilities), ZERO)
    net_worth = total_assets - total_liabilities
    rows: dict[tuple, list[dict]] = {}
    for side, lines in ((1, assets), (-1, liabilities)):
        for of in lines:
            if of["amount"]:
                key = (_class(of), _liquidity(of), of["source_currency"])
                thing = {"name": of["name"], "value": side * of["amount"]}
                thing |= {"account_id": of["account_id"], "holdings": "holdings" in of}
                rows.setdefault(key, []).append(thing)
    found = []
    for (asset_class, liquidity, currency), lines in sorted(rows.items()):
        value = sum((of["value"] for of in lines), ZERO)
        found.append(
            {
                "asset_class": asset_class,
                "liquidity": liquidity,
                "source_currency": currency,
                "value": value,
                "percent": Ratio.fraction(value, net_worth).to_percent() if net_worth else None,  # of net worth
                "lines": lines,
            }
        )
    return {
        "as_of_date": day,
        "currency": books.base,
        "include_restricted": include_restricted,
        "excluded_holdings": excluded_holdings,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "net_worth": net_worth,
        "rows": found,
        "fx_warnings": sheet["fx_warnings"],
    }
