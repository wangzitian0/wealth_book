"""The lines of the balance sheet and of the income statement as trees: under the upper levels of the accounting standard
of the person, the categories, and the person's own nodes. Each line says which node it stands on, and the statement
lists the nodes that have something."""

from collections.abc import Sequence
from uuid import UUID

from wealth_book import book, pricing
from wealth_book.ledger import AccountType, Nature
from wealth_book.reporting.books import Books

# Of the accounts and the typed values that the books hold, those that are not current.
_LONG = (
    Nature.PROPERTY,
    Nature.INVESTMENT_PROPERTY,
    Nature.RETIREMENT_AND_INSURANCE,
    Nature.RESTRICTED_COMPENSATION,
    Nature.OTHER_ASSET,
    Nature.LOAN,
    Nature.MORTGAGE,
)
_ASSETS = {book.Standard.HK: ("non_current", "current"), book.Standard.US: ("current", "non_current")}


# The node of what sales and redemptions gained or lost, beside that of dividends.
REALIZED = "REALIZED_GAIN"


def gain_accounts(books: Books) -> set[UUID]:
    """The accounts of the gains that sales realized."""
    return {of.gain.account_id for of in books.holdings.booked.values() if of.gain}


def earned(books: Books, lines: Sequence[dict]) -> list[dict]:
    """Put on each line of income and spending the node that it stands on (`node`), and whether it is the node's own
    money (`own`) or that of an account with a name of its own. What is to confirm stands on no node."""
    own = {(of.category, of.name): of for of in books.nodes}
    by_ref = {of.ref: of for of in books.nodes}
    upper = {(of.code, of.account): key for key, of in book.UPPER.items()}
    order = [*book.SIDES.values(), *book.LABELS[books.standard]]
    found: dict[str, dict] = {}

    def node(key: str, parent: str | None, kind: str, label: str) -> str:
        found.setdefault(key, {"key": key, "parent": parent, "kind": kind, "label": label})
        return key

    def upper_node(key: str) -> str:
        side = key.split(".")[0]
        return node(key, node(side, None, "side", side), "upper", book.LABELS[books.standard][key])

    def category_node(category: book.Category) -> str:
        side = book.SIDES[book.CATEGORIES[category].type]
        return node(category.value, upper_node(book.upper_of(category, side)), "category", category.value)

    def own_node(of: book.Node) -> str:
        if of.parent in by_ref:
            above = own_node(by_ref[of.parent])
        else:
            above = upper_node(of.parent) if of.parent in book.UPPER else category_node(book.Category(of.parent))
        return node(of.ref, above, "own", of.name)

    gains = gain_accounts(books)
    for line in lines:
        category = book.Category(line["category"]) if line["category"] else None
        name = books.accounts[line["account_id"]].name
        line["own"] = False
        if line["account_id"] in gains:
            above = upper_node(book.upper_of(category, book.SIDES[line["type"]]))
            line["node"], line["own"] = node(REALIZED, above, "category", REALIZED), True
        elif category is book.Category.TO_CONFIRM:
            line["node"] = None
        elif said := own.get((category, name)):
            line["node"], line["own"] = own_node(said), True
        elif key := upper.get((category, name)):
            line["node"], line["own"] = upper_node(key), True
        elif category is None or book.CATEGORIES[category].type not in book.SIDES:
            line["node"] = upper_node(book.upper_of(None, book.SIDES[line["type"]]))
        else:
            line["node"], line["own"] = category_node(category), name == book.CATEGORIES[category].account
    return sorted(found.values(), key=lambda of: order.index(of["key"]) if of["key"] in order else len(order))


def _long_term(line: dict) -> bool:
    if kind := line.get("kind"):
        if line["type"] is AccountType.LIABILITY:
            return kind is pricing.Kind.MORTGAGE_BALANCE
        return pricing.KINDS[kind].liquidity is not pricing.Liquidity.LIQUID
    return not line.get("holdings") and line["nature"] in _LONG


def held(books: Books, assets: Sequence[dict], liabilities: Sequence[dict]) -> list[dict]:
    """Put on each line of the balance sheet its level: current or not. A part of an account stands where that account
    does. Give the levels that have a line."""
    levels = {}
    for side, lines, order in (
        ("assets", assets, _ASSETS[books.standard]),
        ("liabilities", liabilities, ("current", "non_current")),
    ):
        by_id = {line["account_id"]: line for line in lines if not line.get("holdings")}
        for line in lines:
            top = line
            while top["parent_id"] in by_id:
                top = by_id[top["parent_id"]]
            line["node"] = f"{side}.{'non_current' if _long_term(top) else 'current'}"
        for level in order:
            key = f"{side}.{level}"
            if any(line["node"] == key for line in lines):
                label = f"{level}_{side}"
                if label == "non_current_liabilities" and books.standard is book.Standard.US:
                    label = "long_term_liabilities"
                levels[key] = {"key": key, "parent": None, "kind": "upper", "label": label}
    return list(levels.values())
