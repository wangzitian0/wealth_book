"""Where the cash of a period came from and went, from the entries that touch cash, by the labels of one group.

Cash is what the bank accounts hold and the money on its way between two of them. An entry that moves it is filed by its
other side: under the label of what was bought or received, each posting of a split under its own, and a repayment of a
card under the labels of what it paid.
What no record says of a balance is a figure of its own (`unexplained`), worked out in its currency and said at the
rate of the last day. What a statement does not add up to is apart from it (`statement_difference`). The first balance of an account that a file states is no movement: on the first day it is part of
the cash at the beginning, later it is an adjustment. A movement is taken at the rate of its day and the two ends at the
rate of theirs; the difference is the effect of the rates, and so is what the two sides of an exchange differ by. A card
paid with money of another currency takes what was paid, and no rate is in it.
"""

from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import book, ledger, portfolio
from wealth_book.ledger import AccountType, Direction, Nature
from wealth_book.money import to_money
from wealth_book.platform.errors import Invalid, NotFound
from wealth_book.reporting.books import ZERO, Books, closing, missing_rates, told_apart, unrated
from wealth_book.reporting.income_statement import earned
from wealth_book.reporting.settlement import settled
from wealth_book.reporting.unexplained import months_between, on_statement

CASH = (Nature.BANK, Nature.IN_TRANSIT)
EXCHANGE = (Nature.FX_GAIN, Nature.FX_LOSS)
NO_LABEL = "No label"


def _delta(each: ledger.Line, amount: Decimal) -> Decimal:
    """What the line does to the cash: above zero for a debit."""
    return ledger.sign(each, AccountType.ASSET) * amount


def _shares(amounts: list[Decimal], value: Decimal, native: Decimal) -> list[tuple[Decimal, Decimal]]:
    """A movement cut as its parts are: in the base currency and in its own. The last one takes what rounding leaves."""
    whole, found = sum(amounts, ZERO), []
    for number, amount in enumerate(amounts, 1):
        if number == len(amounts):
            found.append((value - sum((of for of, _ in found), ZERO), native - sum((of for _, of in found), ZERO)))
        else:
            found.append((to_money(value * amount / whole), to_money(native * amount / whole)))
    return found


def as_received(entry: ledger.Entry, sale: portfolio.Booked) -> ledger.Entry:
    """A sale as its money moved: what it gained or lost is in what the investments gave for it, so the cash flow has
    all of it as that trade. The income statement reads the two lines."""
    cost, gain = sale.line, sale.gain
    amount = cost.amount + (gain.amount if gain.direction is cost.direction else -gain.amount)
    lines = [replace(cost, amount=amount) if each == cost else each for each in entry.lines if each != gain]
    return replace(entry, lines=tuple(lines))


def _paid_across(books: Books, part: ledger.Entry, cash: list, others: list, paid: dict) -> ledger.Line | None:
    """The line of the card that was paid with money of another currency, where the entry pays one such card."""
    money = {each.currency for each in cash}
    found = [
        each
        for each in others
        if each.direction is Direction.DEBIT and paid.get((part.part, each.account_id, each.currency))
    ]
    return found[0] if len(money) == 1 and len(found) == 1 and found[0].currency not in money else None


def _by_label(tree: book.Tree, lines: list[dict]) -> list[dict]:
    """What each label comes to, with what is under it (`total`) and by itself (`own`), a label before those under it.
    What nothing files comes last."""
    own: defaultdict[UUID | None, Decimal] = defaultdict(Decimal)
    total: defaultdict[UUID | None, Decimal] = defaultdict(Decimal)
    for line in lines:
        own[line["tag_id"]] += line["amount"]
        at = line["tag_id"]
        total[at] += line["amount"]
        while at and tree.tags[tree.tags[at].parent_id].parent_id:  # up to the labels of the group
            at = tree.tags[at].parent_id
            total[at] += line["amount"]
    found = [
        {
            "tag_id": tag.id,
            "parent_id": tag.parent_id if tree.tags[tag.parent_id].parent_id else None,
            "name": tag.name,
            "total": total[tag.id],
            "own": own.get(tag.id, ZERO),
        }
        for tag in tree.tags.values()
        if tag.id in total
    ]
    if None in total:
        found.append({"tag_id": None, "parent_id": None, "name": NO_LABEL, "total": total[None], "own": own[None]})
    return found


def _unsaid_line(books: Books, account_id: UUID, currency: str) -> dict:
    name = books.accounts[account_id].name
    line = {"account_id": account_id, "name": name, "amount": ZERO, "source_currency": currency}
    return line | {"native_amount": ZERO, "months": set()}


def _said_at(books: Books, found: dict[tuple, dict], missing: set[str], end: date) -> tuple[list[dict], Decimal]:
    """The lines of what no record says, each at the rate of the last day, and what they come to."""
    for row in found.values():
        if row["source_currency"] not in missing:
            row["amount"] = closing(books, row["native_amount"], row["source_currency"], end)
    lines = sorted(found.values(), key=lambda row: (row["name"], row["source_currency"]))
    return [row | {"months": sorted(row["months"])} for row in lines], sum((row["amount"] for row in lines), ZERO)


def cash_flow(books: Books, start: date, end: date, group_id: UUID | None = None) -> dict:
    """`group_id`: the group of labels that the movements are filed by; without one, the first of them. A group that
    takes several labels of a transaction would add the same money up more than once: it cannot head the statement."""
    tree = books.labels.tree
    group_id = group_id or tree.groups()[0].id
    if group_id not in tree.tags or tree.tags[group_id].parent_id is not None:
        raise NotFound("There is no such group of labels")
    if tree.tags[group_id].several:
        raise Invalid("A group that takes several labels of a transaction cannot head the cash flow statement")
    return flow_of(books, start, end, group_id)


def flow_of(books: Books, start: date, end: date, group_id: UUID) -> dict:
    """The statement by the labels of any group. `moves`: each part of the money that the lines add up, with what was
    bought with it (`bought`, None: no purchase is known), its category and posting, the entry that paid, and whether it
    paid a card for what no record says (`no_detail`)."""
    tree = books.labels.tree
    held = [entry for entry in books.entries if entry.day <= end]  # day by day
    paid = settled(books.accounts, held)
    missing = unrated(books, held)
    prior = start - timedelta(days=1) if start > date.min else start
    # Of each cash account and currency: before the period, up to its end, and what was booked inside it.
    before: defaultdict[tuple, Decimal] = defaultdict(Decimal)
    until: defaultdict[tuple, Decimal] = defaultdict(Decimal)
    booked: defaultdict[tuple, Decimal] = defaultdict(Decimal)
    # The balances stated on the first day: in the base currency, and by currency where there is no rate.
    opened, adjustment, spread = ZERO, ZERO, ZERO
    said_booked = ZERO  # what the unexplained comes to at the rates of its days
    behind: list[tuple[ledger.Entry, Decimal]] = []  # the entries that the unexplained is made of
    opened_unconverted: defaultdict[str, Decimal] = defaultdict(Decimal)
    moved: dict[tuple, dict] = {}  # by label, currency and direction: the line of the report
    unsaid: dict[tuple, dict] = {}  # by cash account and currency: what moved and no record says
    stated: dict[tuple, dict] = {}  # by the same: what moved and the statement of the days does not add up to
    behind_stated: list[tuple[ledger.Entry, Decimal]] = []
    moves: list[dict] = []
    gaps, reasons = set[str](), set[str]()
    late = set[str]()  # the accounts of which the first balance is inside the period
    first_day: dict[UUID, date] = {}  # of each cash account
    sales = {of.entry.part: of for of in books.holdings.booked.values() if of.gain}
    for entry in held:
        if sale := sales.get(entry.part):
            entry = as_received(entry, sale)
        cash, others = [], []
        for each in entry.lines:
            (cash if books.accounts[each.account_id].nature in CASH else others).append(each)
        if not cash:
            continue
        for each in cash:
            first_day.setdefault(each.account_id, entry.day)
        value = ZERO  # of the movement, in the base currency
        for each in cash:
            key = (each.account_id, each.currency)
            until[key] += _delta(each, each.amount)
            if entry.day < start:
                before[key] += _delta(each, each.amount)
            elif each.currency not in missing:
                in_base = _delta(each, ledger.base_amount(each, books.base))
                booked[key] += in_base
                value += in_base
        if entry.day < start or not others:
            continue
        if any(books.accounts[each.account_id].nature is Nature.UNEXPLAINED for each in others):
            differs = on_statement(books, entry)
            found, seen = (stated, behind_stated) if differs else (unsaid, behind)
            months = months_between(entry.gap_from, entry.gap_to)
            gaps.update(months)
            at_end = ZERO
            for each in cash:
                if each.currency not in missing:
                    said_booked += _delta(each, ledger.base_amount(each, books.base))
                    at_end += closing(books, _delta(each, each.amount), each.currency, end)
                key = (each.account_id, each.currency)
                row = found.setdefault(key, _unsaid_line(books, *key))
                row["native_amount"] += _delta(each, each.amount)
                row["months"].update(months or [f"{entry.day:%Y-%m}"])
            seen.append((entry, at_end))
            continue
        kinds = {books.accounts[each.account_id].type for each in others}
        opening = any(books.accounts[each.account_id].nature is Nature.OPENING for each in others)
        # A balance that a file or a person states, or that a file does not explain: its one other side is cash.
        if opening or AccountType.EQUITY in kinds and not entry.typed:
            if entry.day == start and all(first_day[each.account_id] == start for each in cash):
                opened += value
                for each in cash:
                    if each.currency in missing:
                        opened_unconverted[each.currency] += _delta(each, each.amount)
                continue
            adjustment += value
            if opening:
                late.update(books.accounts[each.account_id].name for each in cash)
            reasons.add("opening_coverage_starts_after_period")
            continue
        across = _paid_across(books, entry, cash, others, paid)
        if across:  # what the two currencies differ by at the rates of the day is part of what was paid
            others = [each for each in others if books.accounts[each.account_id].nature not in EXCHANGE]
        moved_by = value  # in the base currency
        # The sides that are not cash say where it went. In the base currency they add up to what the cash moved by.
        for other, posting in zip(entry.lines, book.postings(entry.lines), strict=True):
            account = books.accounts[other.account_id]
            if account.nature in CASH or across and account.nature in EXCHANGE:
                continue
            currency = other.currency
            value = -_delta(other, ledger.base_amount(other, books.base) or ZERO)
            native = -_delta(other, other.amount)
            if account.nature in EXCHANGE:
                spread += value  # what two sides of an exchange differ by is an effect of the rates
                continue
            debts = paid.get((entry.part, account.id, currency)) if other.direction is Direction.DEBIT else None
            if other is across:  # all that the money moved by, less what else it paid for, in its own currency
                currency = cash[0].currency
                value = moved_by + sum(
                    (
                        _delta(each, ledger.base_amount(each, books.base) or ZERO)
                        for each in others
                        if each is not other
                    ),
                    ZERO,
                )
                money = sum((_delta(each, each.amount) for each in cash), ZERO)
                # Money of a currency without a rate comes to nothing in the base one: all of it is what was paid.
                native = value if currency == books.base else to_money(money * value / moved_by) if moved_by else money
            if debts:  # a card was paid: each part is of what was bought
                of_whom = [(of.entry, of.category, of.posting, of.account_id or account.id) for of in debts]
                parts = _shares([of.amount for of in debts], value, native)
            else:
                of_whom, parts = [(entry, other.category, posting, account.id)], [(value, native)]
            for (bought, category, split_on, booked_to), (value, native) in zip(of_whom, parts, strict=True):
                filed = books.labels.of(bought.id, group_id, category, split_on).tag_ids if bought else ()
                tag_id = filed[0] if filed else None
                direction = "in" if native > 0 else "out"
                path = tree.path(tag_id) if tag_id else []
                row = moved.setdefault(
                    (tag_id, currency, direction),
                    {
                        "line_id": f"{direction}-{tag_id or 'none'}-{currency}".lower(),
                        "tag_id": tag_id,
                        "path": path,
                        "direction": direction,
                        "description": " › ".join(path) or NO_LABEL,
                        "confirmed": True,
                        "amount": ZERO,
                        "source_currency": currency,
                        "native_amount": ZERO,
                        "entries": [],
                        "paid_for": {},  # by `Entry.part` of a payment of a card: what its parts were bought with
                    },
                )
                row["confirmed"] = row["confirmed"] and books.accounts[booked_to].confirmed
                row["amount"] += value
                row["native_amount"] += native
                row["entries"].append((entry, native))
                moves.append(
                    {
                        "bought": bought,
                        "category": category,
                        "posting": split_on,
                        "paid": entry,
                        "amount": value,
                        "tag_id": tag_id,
                        "no_detail": bool(debts) and bought is None,
                    }
                )
                if debts:
                    row["paid_for"].setdefault(entry.part, []).append(
                        {
                            "transaction_id": bought.id if bought else None,
                            "day": bought.day if bought else None,
                            "memo": bought.memo if bought else "",
                            "amount": native,
                        }
                    )

    beginning, ending, effect = opened, ZERO, ZERO
    unconverted: defaultdict[str, list[Decimal]] = defaultdict(lambda: [ZERO, ZERO])  # at the start and at the end
    for currency, amount in opened_unconverted.items():
        unconverted[currency][0] += amount
    for key, amount in until.items():
        currency = key[1]
        if currency in missing:
            unconverted[currency][0] += before[key]
            unconverted[currency][1] += amount
            continue
        at_start, at_end = closing(books, before[key], currency, prior), closing(books, amount, currency, end)
        beginning += at_start
        ending += at_end
        effect += at_end - at_start - booked[key]

    lines = told_apart(sorted(moved.values(), key=lambda row: (-abs(row["amount"]), row["line_id"])), "description")
    classified = sum((row["amount"] for row in lines), ZERO)
    unexplained, unsaid_total = _said_at(books, unsaid, missing, end)
    differences, stated_total = _said_at(books, stated, missing, end)
    effect += spread + said_booked - unsaid_total - stated_total
    difference = ending - beginning - (classified + unsaid_total + stated_total + adjustment + effect)
    if missing:
        reasons.add("missing_fx_rate")
    return {
        "start_date": start,
        "end_date": end,
        "currency": books.base,
        "group_id": group_id,
        "lines": lines,
        "by_label": _by_label(tree, lines),
        "unexplained_of": unexplained,
        "statement_difference_of": differences,
        # A line as `trace.behind` takes one, of `cash_bridge.unexplained`.
        "unexplained_behind": {"source_currency": books.base, "native_amount": unsaid_total, "entries": behind},
        "statement_difference_behind": {
            "source_currency": books.base,
            "native_amount": stated_total,
            "entries": behind_stated,
        },
        "moves": moves,
        "summary": {
            "net_cash_flow": ending - beginning - adjustment,
            "beginning_cash": beginning,
            "ending_cash": ending,
        },
        "cash_bridge": {
            "classified_activity": classified,
            "unexplained": unsaid_total,
            "statement_difference": stated_total,
            "fx_effect": effect,
            "opening_stock_adjustment": adjustment,
            "opening_gap_months": sorted(gaps),
            "cash_delta": ending - beginning,
            "discrepancy": difference,
            "reconciles": difference == 0,
        },
        "unconverted_cash": [
            {"currency": currency, "beginning_cash": first, "ending_cash": last}
            for currency, (first, last) in sorted(unconverted.items())
        ],
        "proof_state": "unproven" if reasons else "proven",
        "proof_reasons": sorted(reasons),
        "late_accounts": sorted(late),
        "fx_warnings": missing_rates(books, missing),
    }


_STEPS = ("realized_gain", "non_cash_value", "card_debt", "fund_trades", "asset_purchases", "loan_principal", "in_transit",
          "unexplained_not_in_bank", "statement_difference", "rates")  # fmt: skip


def _step(account: ledger.Account, with_cash: bool) -> str:
    """What stands between profit and cash on a line of an account that is neither cash nor income nor spending."""
    if account.nature in (Nature.LOAN, Nature.MORTGAGE):
        return "loan_principal"
    if account.type is AccountType.LIABILITY:
        return "card_debt"
    if account.nature is Nature.OUTSIDE:
        return "in_transit"
    if not with_cash:
        return "non_cash_value"
    traded = (Nature.INVESTMENT, Nature.FUND, Nature.RESTRICTED_COMPENSATION)
    return "fund_trades" if account.nature in traded else "asset_purchases"


def _in_and_out(key: str, amounts: list[Decimal]) -> dict:
    money_in = sum((of for of in amounts if of > 0), ZERO)
    money_out = -sum((of for of in amounts if of < 0), ZERO)
    return {"key": key, "money_in": money_in, "money_out": money_out, "net": money_in - money_out}


def cash_bridge(books: Books, start: date, end: date, group_id: UUID | None = None) -> dict:
    """From the operating profit of a period to the net cash flow of its statement: every entry that is in one and not
    in the other, by what its other side is. And what of the statement no label of the group takes."""
    flow = cash_flow(books, start, end, group_id)
    income = earned(books, start, end)
    held = [entry for entry in books.entries if entry.day <= end]
    paid = settled(books.accounts, held)
    steps: defaultdict[str, Decimal] = defaultdict(Decimal)
    sales = {of.entry.part: of for of in books.holdings.booked.values() if of.gain}
    steps["rates"] = flow["cash_bridge"]["fx_effect"]
    # The income statement says what is unexplained of everything, the cash flow of the money accounts alone.
    steps["unexplained_not_in_bank"] = flow["cash_bridge"]["unexplained"] - income["unexplained"]
    # What a statement does not add up to moved the cash and is in no profit.
    steps["statement_difference"] = flow["cash_bridge"]["statement_difference"]
    for entry in held:
        if entry.day < start:
            continue
        cash, others = [], []
        for each in entry.lines:
            (cash if books.accounts[each.account_id].nature in CASH else others).append(each)
        natures = {books.accounts[each.account_id].nature for each in others}
        equity = any(books.accounts[each.account_id].type is AccountType.EQUITY for each in others)
        # What is unexplained is counted above; a stated balance is no movement, as in the statement.
        if Nature.UNEXPLAINED in natures or cash and (Nature.OPENING in natures or equity and not entry.typed):
            continue
        sides = []  # neither cash nor income nor spending
        for each in others:
            account = books.accounts[each.account_id]
            if account.type not in (AccountType.INCOME, AccountType.EXPENSE) or account.nature in EXCHANGE:
                sides.append(each)
        if not cash and len(sides) == len(others):
            continue  # it touches neither money nor profit
        across = _paid_across(books, entry, cash, others, paid) if cash else None
        for each in sides:
            account = books.accounts[each.account_id]
            value = -_delta(each, ledger.base_amount(each, books.base) or ZERO)
            if account.nature not in EXCHANGE:
                steps[_step(account, bool(cash))] += value
            elif across or not cash:  # else the statement has it among the effects of the rates
                steps["rates"] += value
        # A gain is inside the profit and inside the money received: taken out of the one and put with the other, the
        # step of what was sold says the money and not its cost.
        if sale := sales.get(entry.part):
            gain = -_delta(sale.gain, ledger.base_amount(sale.gain, books.base) or ZERO)
            steps["realized_gain"] -= gain
            steps[_step(books.accounts[sale.line.account_id], bool(cash))] += gain

    unlabelled, blind = [], []  # what no label takes, and of it the debt of a card that no purchase is behind
    for line in flow["lines"]:
        if line["tag_id"] is not None:
            continue
        unknown = sum(
            (of["amount"] for paid_for in line["paid_for"].values() for of in paid_for if not of["transaction_id"]),
            ZERO,
        )
        of_cards = to_money(line["amount"] * unknown / line["native_amount"]) if line["native_amount"] else ZERO
        blind.append(of_cards)
        unlabelled.append(line["amount"] - of_cards)
    buckets = [
        _in_and_out("no_label", unlabelled),
        _in_and_out("card_without_rows", blind),
        _in_and_out("unexplained", [of["amount"] for of in flow["unexplained_of"]]),
    ]
    summary = flow["summary"]
    return {
        "currency": books.base,
        "operating_profit": income["net_income"],
        "steps": [{"key": key, "amount": steps[key]} for key in _STEPS if steps[key]],
        "net_cash_flow": summary["net_cash_flow"],
        "opening_cash": summary["beginning_cash"],
        "closing_cash": summary["ending_cash"],
        "buckets": [of for of in buckets if of["money_in"] or of["money_out"]],
    }
