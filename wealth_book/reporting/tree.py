"""The lines of the balance sheet and of the income statement as trees: under the upper levels of the accounting standard
of the person, the categories, and the person's own nodes. Each line says which node it stands on, and the statement
lists the nodes that have something."""

from collections.abc import Sequence
from uuid import UUID

from wealth_book import book, pricing
from wealth_book.ledger import AccountType, Nature
from wealth_book.reporting.books import Books

# The level of the balance sheet that an account of each nature, or a typed value of each kind, stands on. An account
# that nobody said the nature of is money. What is not named here, or has no level in a standard, is a private asset.
_LEVEL = {
    None: "cash",
    Nature.BANK: "cash",
    Nature.IN_TRANSIT: "cash",
    Nature.OUTSIDE: "cash",
    Nature.INVESTMENT: "fair_value",
    Nature.RESTRICTED_COMPENSATION: "fair_value",
    Nature.FUND: "funds",
    Nature.INVESTMENT_PROPERTY: "investment_property",
    pricing.Kind.ESOP: "fair_value",
    pricing.Kind.RSU: "fair_value",
    pricing.Kind.STOCK_OPTIONS: "fair_value",
    pricing.Kind.LET_PROPERTY_VALUE: "investment_property",
}


# The node of what sales and redemptions gained or lost, beside that of dividends.
REALIZED = "REALIZED_GAIN"


def gain_accounts(books: Books) -> set[UUID]:
    """The accounts of the gains that sales realized, of securities and of things."""
    found = {of.gain.account_id for of in books.holdings.booked.values() if of.gain}
    return found | {of.account_id for of in books.thing_sales.values()}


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


def _level(books: Books, line: dict) -> str:
    if line["type"] is AccountType.LIABILITY:
        return "liabilities.financial"
    if line.get("holdings"):  # units of a fund where the account is one of funds, and securities otherwise
        holder = books.accounts.get(line["account_id"])
        of = Nature.FUND if holder and holder.nature is Nature.FUND else Nature.INVESTMENT
    else:
        of = line.get("kind") or line["nature"]
    found = f"assets.{_LEVEL.get(of, 'private')}"
    return found if found in book.HELD[books.standard] else "assets.private"


def held(books: Books, assets: Sequence[dict], liabilities: Sequence[dict]) -> list[dict]:
    """Put on each line of the balance sheet the level of the category tree that it stands on. A part of an account
    stands where that account does. Give the levels that have a line."""
    for lines in (assets, liabilities):
        by_id = {line["account_id"]: line for line in lines if not line.get("holdings")}
        for line in lines:
            top = line
            while top["parent_id"] in by_id:
                top = by_id[top["parent_id"]]
            line["node"] = _level(books, top)
    stands = {line["node"] for line in [*assets, *liabilities]}
    return [
        {"key": key, "parent": None, "kind": "upper", "label": label}
        for key, label in book.HELD[books.standard].items()
        if key in stands
    ]


# The group of the home screen that the lines of each level of the balance sheet add up in.
_HOME = {"assets.fair_value": "investments", "assets.funds": "investments", "assets.investment_property": "property"}
_HOMES_OF = (Nature.PROPERTY, Nature.INVESTMENT_PROPERTY, pricing.Kind.PROPERTY_VALUE, pricing.Kind.LET_PROPERTY_VALUE)
HOME_GROUPS = ("property", "investments", "cash", "debts", "other", "in_transit")


def home_group(line: dict) -> str:
    """The few groups of the home screen are the levels of the balance sheet (`held` has put each line on one), but
    for two of them that the home screen tells apart: money on its way, and the homes among the private assets."""
    if line["type"] is AccountType.LIABILITY:
        return "debts"
    if line["node"] == "assets.cash":
        return "in_transit" if line["nature"] is Nature.IN_TRANSIT else "cash"
    if group := _HOME.get(line["node"]):
        return group
    return "property" if (line.get("kind") or line["nature"]) in _HOMES_OF else "other"
