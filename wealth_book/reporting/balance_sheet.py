"""Assets, liabilities and equity at the end of a day.

What is held and owed is taken at the rate of that day. Equity and net income are taken at the rates of the days they
were booked, and what no record says at that of the day of the sheet. What the rates differ by is said on two lines of
its own: unrealized FX on what is held or owed, and the translation adjustment, which also takes what the rates made or
lost on money that is no longer held. What
the securities that are held are worth above what was paid for them is a third (`holdings`), and what a person typed
that things are worth, less what is typed as owed, a fourth (`typed_values`, less the repayments that a typed loan
balance has taken off already). What statements do not add up to is a line of its own (`statement_difference`), as it is
no income. An account or debt that no file states a balance of is never below zero: it counts as nothing there, its
line says `balance_unknown`, and equity takes the other side (`unstated`). So
assets = liabilities + equity + net income + statement differences + unrealized FX + translation adjustment +
investment gain + typed values.
Of a thing that a person added and then typed a value of, that last line holds the value less what was booked of it.

The lines after net income hold what the rates, the holdings and the typed values differ by, so a sheet is off only by
entries whose debits and credits differ: `unbalanced` names them.

What no record says of a balance (`unexplained`) is in the profit: each line of an account or of a holding says how
much of it that is. Units that a list shows and no record paid for count there at their value, not as a gain.

Without the restricted, what cannot be had and what is owed on it are on no line and in no total; `excluded_holdings`
names them by class, with their amounts. A debt of the books that is left out stands in the typed values, so the sheet
still adds up.
"""

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from uuid import UUID

from wealth_book import ledger, pricing
from wealth_book.ledger import AccountType, Nature
from wealth_book.reporting import tree
from wealth_book.reporting.books import (
    ZERO,
    Books,
    Sum,
    by_name,
    closing,
    line,
    missing_rates,
    sums,
    unrated,
)
from wealth_book.reporting.holdings import valuation
from wealth_book.reporting.typed_values import (
    excluded,
    held_by_account,
    out_of_reach,
    repaid,
    typed_over,
    typed_values,
)
from wealth_book.reporting.unexplained import of_balances, of_securities
from wealth_book.reporting.unstated import is_unknown

_OWN = (Nature.BANK, Nature.CARD)


def balance_sheet(books: Books, day: date, include_restricted: bool = True) -> dict:
    held = [entry for entry in books.entries if entry.day <= day]
    securities = valuation(books, day)
    typed = typed_values(books, day)
    missing = unrated(books, held) | securities.missing | typed.missing
    of_units = [of for of in of_securities(books, day) if of.currency not in missing]
    # By account and currency: what of the balance of the account, or of the holdings, no record says.
    unsaid: defaultdict[tuple[UUID, str], Decimal] = defaultdict(Decimal)
    for of in of_balances(books, held):
        unsaid[of.account_id, of.currency] += of.amount
    lines: dict[AccountType, list[dict]] = {AccountType.ASSET: [], AccountType.LIABILITY: [], AccountType.EQUITY: []}
    unrealized = settled = income_booked = net_income = ZERO  # settled: by the rates, on what is no longer held
    differences = ZERO  # what statements do not add up to
    found = sums(books, held)
    paid = ZERO  # what the lists take the place of, as it was booked
    for key, of in securities.replaced.items():
        found[key].native -= of.native
        found[key].booked -= of.booked
        replaced: Counter[tuple] = Counter()  # by `Entry.part`
        for entry, amount in of.entries:
            replaced[entry.part] += amount
        left: dict[tuple, tuple[ledger.Entry, Decimal]] = {}
        for entry, amount in found[key].entries:
            left[entry.part] = entry, amount + left.get(entry.part, (entry, ZERO))[1]
        found[key].entries = [
            (entry, amount - replaced[at]) for at, (entry, amount) in left.items() if amount != replaced[at]
        ]
        paid += of.booked
    paid_off = repaid(books, day)  # what a typed balance has taken off already is not owed less a second time
    for key, of in paid_off.items():
        found[key].native -= of.native
        found[key].booked -= of.booked
        found[key].entries = [each for each in found[key].entries if each not in of.entries]
    stood_for = typed_over(books, typed.replaces)  # the typed value of an added thing stands in its place
    for key, of in stood_for.items():
        found[key].native -= of.native
        found[key].booked -= of.booked
        found[key].entries = [each for each in found[key].entries if each not in of.entries]
    for (account_id, currency), of in found.items():
        account = books.accounts[account_id]
        rated = currency not in missing
        if account.type not in lines:  # income and expense
            if rated:
                side = 1 if account.type is AccountType.INCOME else -1
                income_booked += side * of.booked
                # What no record says is of its currency, and is said at the rate of the day of the sheet.
                unsaid_here = account.nature is Nature.UNEXPLAINED
                amount = side * (closing(books, of.native, currency, day) if unsaid_here else of.booked)
                if account_id in books.on_statements:
                    differences += amount
                else:
                    net_income += amount
            continue
        if not rated:
            amount = ZERO
        elif account.type is AccountType.EQUITY:
            amount = of.booked
        else:
            amount = closing(books, of.native, currency, day)
            differs = (amount - of.booked) * (1 if account.type is AccountType.ASSET else -1)
            if of.native:
                unrealized += differs
            else:  # all of it was changed back or paid off: what its rates differed by is made or lost
                settled += differs
        unknown = is_unknown(books, account_id, day)
        if account.nature in _OWN or of.native or amount or unknown:
            part = {"balance_unknown": True} if unknown else {}
            if account.type is not AccountType.EQUITY:
                came_in = unsaid.get((account_id, currency), ZERO) if rated else ZERO
                way = -1 if account.type is AccountType.LIABILITY else 1  # of a debt, what came in is owed no more
                part["unexplained"] = way * closing(books, came_in, currency, day)
            lines[account.type].append(line(account, currency, amount, of) | part)
    lines[AccountType.ASSET] += securities.lines
    # An account that others are part of is shown with them, also when nothing is on it.
    shown = {each["account_id"] for of in lines.values() for each in of}
    for each in [each for of in lines.values() for each in of]:
        holder = books.accounts.get(each["parent_id"])
        while holder and holder.id not in shown and holder.type in lines:
            lines[holder.type].append(line(holder, holder.currency, ZERO, Sum()))
            shown.add(holder.id)
            holder = books.accounts.get(holder.parent_id)
    # An account that a person opened is there before money is on it.
    for account_id in books.opened:
        account = books.accounts.get(account_id)
        if account and account.type in lines and account.type is not AccountType.EQUITY and account.active is not False:
            if not any(each["account_id"] == account_id for each in lines[account.type]):
                lines[account.type].append(line(account, account.currency, ZERO, Sum()))
    investment = sum((each["amount"] for each in securities.lines), ZERO) - paid
    # Units that no record paid for are no gain: what they are worth is unexplained, and in the profit.
    for of in of_units:
        value = closing(books, of.amount, of.currency, day)
        investment -= value
        net_income += value
        income_booked += value  # nothing was booked of it, so no rate differs
        for each in securities.lines:
            if (each["account_id"], each["source_currency"]) == (of.account_id, of.currency):
                each["unexplained"] = each.get("unexplained", ZERO) + value
    adjustment = sum((each["amount"] * (1 if each["type"] is AccountType.ASSET else -1) for each in typed.lines), ZERO)
    adjustment += sum((of.booked for of in paid_off.values()), ZERO)  # below zero: money paid it, not a new value
    adjustment -= sum((of.booked for of in stood_for.values()), ZERO)  # booked already, so no new value of that much
    for each in typed.lines:
        side = lines[each["type"]]
        of_it = (each["account_id"], each["source_currency"])
        # What was added to the thing after the day of its value is of the same line.
        if since := next((of for of in side if (of["account_id"], of["source_currency"]) == of_it), None):
            side.remove(since)
            amounts = {name: each[name] + since[name] for name in ("amount", "native_amount")}
            each = each | amounts | {"entries": since["entries"]}
        side.append(each)
    for each in lines[AccountType.ASSET]:
        if why := held_by_account(books, each):
            each["liquidity"] = why
    for each in [each for of in lines.values() for each in of]:
        if (gone := books.carried.get(each["account_id"])) and day >= gone.statement_end:
            each["carried_from"] = gone.listed_until
    # What prices a line in another currency: the rate, and the day that it closed on.
    for each in [each for of in lines.values() for each in of]:
        foreign = each["source_currency"] != books.base
        if foreign and (found_close := pricing.close_before(books.rates.get(each["source_currency"]), day)):
            each["rate_day"], each["rate"] = found_close
    excluded_holdings: list[dict] = []
    if not include_restricted:
        excluded_holdings = excluded(lines[AccountType.ASSET], lines[AccountType.LIABILITY], missing)
        held_back, owed_on_it = out_of_reach(lines[AccountType.ASSET], lines[AccountType.LIABILITY])
        for side, left_out in ((AccountType.ASSET, held_back), (AccountType.LIABILITY, owed_on_it)):
            lines[side] = [each for each in lines[side] if each not in left_out]
        adjustment += sum((each["amount"] for each in owed_on_it), ZERO) - sum((of["amount"] for of in held_back), ZERO)
    assets, liabilities, equity = (sum((each["amount"] for each in of), ZERO) for of in lines.values())
    translation = income_booked - net_income - differences + settled
    profits = net_income + differences + unrealized + translation + investment
    difference = assets - (liabilities + equity + profits + adjustment)
    held_back, owed_on_it = out_of_reach(lines[AccountType.ASSET], lines[AccountType.LIABILITY])
    restricted = sum((each["amount"] for each in held_back), ZERO)
    nodes = tree.held(books, lines[AccountType.ASSET], lines[AccountType.LIABILITY])
    return {
        "as_of_date": day,
        "currency": books.base,
        "nodes": nodes,
        "include_restricted": include_restricted,
        "excluded_holdings": excluded_holdings,  # what is left out, by class
        "assets": by_name(lines[AccountType.ASSET]),
        "liabilities": by_name(lines[AccountType.LIABILITY]),
        "equity": by_name(lines[AccountType.EQUITY]),
        "total_assets": assets,
        "total_liabilities": liabilities,
        "total_equity": equity,
        "net_assets": assets - liabilities,
        "restricted_assets": restricted,  # of the total assets: restricted or illiquid
        "net_assets_without_restricted": assets
        - liabilities
        - restricted
        + sum((of["amount"] for of in owed_on_it), ZERO),
        "net_income": net_income,
        "statement_difference": differences,
        "unrealized_fx_gain_loss": unrealized,
        "cta_adjustment": translation,
        "investment_gain_loss": investment,
        "valuation_adjustment": adjustment,
        "trades_to_reconcile": sum(1 for of in books.to_reconcile if of <= day),
        "fx_warnings": missing_rates(books, missing),
        "equation_delta": difference,
        "is_balanced": difference == 0,
    }


def unbalanced(books: Books, day: date) -> dict:
    """The entries that keep the sheet of a day from adding up, as a line of a report (`trace.behind`): each with its
    debits less its credits in the base currency. Together they are the difference of the sheet. A currency without a
    rate is in no total, so its lines count on neither side.
    """
    sheet = balance_sheet(books, day)
    missing = {warning["base_currency"] for warning in sheet["fx_warnings"]}
    off: list[tuple[ledger.Entry, Decimal]] = []
    for entry in books.entries:
        if entry.day > day:
            continue
        debits_less_credits = sum(
            (
                ledger.sign(each, AccountType.ASSET) * ledger.base_amount(each, books.base)
                for each in entry.lines
                if each.currency not in missing
            ),
            ZERO,
        )
        if debits_less_credits:
            off.append((entry, debits_less_credits))
    return {"source_currency": books.base, "native_amount": sheet["equation_delta"], "entries": off}
