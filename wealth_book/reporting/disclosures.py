"""What a package says about its own reports: its notes, what is open up to its last day, and whether it is ready.

All of it is said and none of it stops a package: one that is made with something open, or with figures that
contradict each other, is made and keeps that it was so.
"""

from collections.abc import Iterator, Mapping
from datetime import date
from uuid import UUID

from wealth_book import book
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import ZERO, Books
from wealth_book.reporting.open_points import open_points
from wealth_book.reporting.typed_values import out_of_reach

_NOT_A_FILING = (
    "This personal management report is not a regulated filing, not an audit opinion, not legal advice, and not tax "
    "advice. Accounting and listed-company reporting references are used only as coverage and disclosure discipline."
)
_STATEMENTS = ("balance_sheet", "income_statement", "cash_flow", "holdings")


def _money(amount: object, currency: str) -> str:
    return f"{currency} {amount:,.2f}"


def _says(point: book.Point, until: date) -> Iterator[dict]:
    """One open point in a sentence, with the money that it is about, up to the day."""
    amount, currency = point.amount, point.currency
    if point.kind == "file":
        read = "" if point.unread else " could not be read"
        says = f"{point.name}{read}: {point.reason}"
    elif point.kind == "currency":
        says = f"{point.name} names no currency: its amounts were taken as {currency}."
        currency = None
    elif point.kind == "which_account":
        says = f"Nobody has said which account {point.name} is of."
        currency = None
    elif point.kind == "difference":
        if point.day > until:
            return
        unreached = f"{_money(amount, currency)} between the balances of {point.name} is in no row."
        says = f"{point.name}: {point.reason}" if point.reason else unreached
    elif point.kind == "payer":
        paid = [of.amount for of in point.movements if of.day <= until]
        if not paid:
            return
        amount = sum(paid, ZERO)
        of_it = f"from {point.name} is" if point.money_in else f"paid to {point.name} was"
        says = f"Nobody knows what {_money(amount, currency)} {of_it} for."
    elif point.kind == "receipt":
        if point.day > until:
            return
        moved = "received" if point.money_in else "paid"
        says = f"Nobody has said which account {moved} the {_money(amount, currency)} receipt of {point.name}."
    elif point.kind == "note":
        if point.day > until:
            return
        what = "receipt" if point.receipt else "note"
        says = f"The {what} {point.name} of {_money(amount, currency)} waits for an answer: it is in no report."
    elif point.kind == "same":
        if point.day > until:
            return
        says = (
            f"{point.name} of {_money(amount, currency)} may be in two files: it is counted twice until somebody says."
        )
    elif point.kind == "holding":
        says = f"{point.name} has no value: it is in no total."
    elif point.kind == "omitted":
        if point.day > until:
            return
        kept = f"its balance of {_money(amount, currency)} is carried until somebody says whether it is still there"
        says = f"The statement of {point.day.isoformat()} does not list {point.name}: {kept}."
    elif point.kind == "filing":
        if point.day and point.day > until:
            return
        says = f"{point.name}: filed by its balances, not by its name, and nobody has confirmed it."
    else:  # an account of which nobody knows the kind
        says = f"Nobody has said what kind of account {point.name} is."
    yield {"kind": point.kind, "says": says, "amount": amount, "currency": currency}


async def _open_points(user_id: UUID, until: date) -> list[dict]:
    """The list of what is open, up to the last day of the package."""
    return [each for point in await open_points(user_id, until) for each in _says(point, until)]


def _readiness(reports: Mapping) -> dict:
    """Only figures that contradict each other, or that leave money out of a total, make a package `blocked`."""
    sheet, flow = reports["balance_sheet"], reports["cash_flow"]
    currency = sheet["currency"]
    blockers = []
    unrated = sorted(
        {
            f"{warning['base_currency']}/{warning['quote_currency']}"
            for name in _STATEMENTS
            for warning in reports[name]["fx_warnings"]
            if warning["type"] == "missing_fx_rate"
        }
    )
    if unrated:
        reason = f"No exchange rate for {', '.join(unrated)}: those amounts are in no total."
        blockers.append(("missing_fx_rates", "An exchange rate is missing", reason))
    if not sheet["is_balanced"]:
        reason = f"The balance sheet is off by {_money(sheet['equation_delta'], currency)}."
        blockers.append(("balance_sheet_equation_failed", "The balance sheet does not balance", reason))
    if not flow["cash_bridge"]["reconciles"]:
        left = _money(flow["cash_bridge"]["discrepancy"], currency)
        reason = f"The cash flow leaves {left} of the change in cash unexplained."
        blockers.append(("cash_flow_bridge_failed", "The cash flow does not explain the cash", reason))
    anything = any(sheet[side] for side in ("assets", "liabilities", "equity")) or any(
        reports["income_statement"][side] for side in ("income", "expenses")
    )
    state = "blocked" if blockers else "ready" if anything else "draft"
    return {
        "state": state,
        "blockers": [{"code": code, "label": label, "reason": reason} for code, label, reason in blockers],
    }


def _restricted_treatment(books: Books, sheet: Mapping) -> str:
    """What the balance sheet has of restricted or illiquid holdings, or which of them it leaves out."""
    currency = sheet["currency"]
    whole = sheet if sheet["include_restricted"] else balance_sheet(books, sheet["as_of_date"])
    held, owed = out_of_reach(whole["assets"], whole["liabilities"])
    if not held:
        return "Nothing on the balance sheet of this date is restricted or illiquid."
    if sheet["include_restricted"]:
        return (
            f"The balance sheet includes {_money(sheet['restricted_assets'], currency)} of restricted or illiquid "
            f"holdings. Net worth without them, and without what is owed on them, is "
            f"{_money(sheet['net_assets_without_restricted'], currency)}."
        )
    unrated = {warning["base_currency"] for warning in whole["fx_warnings"]}

    def named(lines: list[dict]) -> str:
        return ", ".join(
            f"{of['name']} "
            + (
                f"{_money(of['native_amount'], of['source_currency'])} (no exchange rate)"
                if of["source_currency"] in unrated
                else _money(of["amount"], currency)
            )
            for of in lines
        )

    owing = f"; owed on them: {named(owed)}" if owed else ""
    return (
        "This package leaves out of the balance sheet what is restricted or illiquid, and what is owed on it: "
        f"{named(held)}{owing}. Net worth with them is {_money(whole['net_assets'], currency)}."
    )


def _notes(books: Books, reports: Mapping, start: date, end: date) -> dict:
    sheet = reports["balance_sheet"]
    currency = sheet["currency"]
    restricted = _restricted_treatment(books, sheet)
    notes = [
        (
            "basis-of-preparation",
            "Basis of Preparation",
            "The package assembles personal finance statements and schedules for management use. It does not assert "
            "compliance with a statutory accounting framework.",
        ),
        (
            "reporting-period-and-currency",
            "Reporting Period and Currency",
            f"The income statement and the cash flow are of {start} to {end}; the balance sheet and the holdings are "
            f"of {end}. Amounts are in {currency}.",
        ),
        (
            "valuation-basis",
            "Valuation Basis",
            "Property, liability and restricted compensation values are those that were typed, the latest of each as "
            "of the date of the balance sheet.",
        ),
        (
            "investment-market-data",
            "Investment Market Data",
            "Holdings are what the latest broker statement of each account lists, less what was sold since, at its "
            "price or a newer one that is stored.",
        ),
        (
            "source-confidence-review",
            "Sources of the totals",
            "Report totals add up the entries of the files in the books and of entries typed by hand; a file that is "
            "not in the books is outside them.",
        ),
        ("restricted-asset-treatment", "Restricted Asset Treatment", restricted),
        (
            "statement-disposition-policy",
            "Categories",
            "A category comes from the answer of the model for each payer, or from the person, whose word wins. Money "
            "whose purpose nobody knows is in the reports as To Confirm.",
        ),
    ]
    return {
        "non_compliance_statement": _NOT_A_FILING,
        "items": [{"note_id": key, "label": label, "disclosure": text} for key, label, text in notes],
    }


async def status(user_id: UUID, reports: Mapping, end: date) -> dict:
    """Whether the statements of a period make a ready package, and what is open up to its last day."""
    return {"readiness": _readiness(reports), "open_points": await _open_points(user_id, end)}


async def disclosures(user_id: UUID, books: Books, reports: Mapping, start: date, end: date) -> dict:
    return await status(user_id, reports, end) | {"notes": _notes(books, reports, start, end)}
