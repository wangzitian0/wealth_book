"""The categories as a tree. The upper levels are those of the accounting standard that the person chose, and nobody
changes them. The categories that the books use stand under those of income and spending, and the person's own nodes
under any of them. Under the levels of assets and liabilities stand the accounts and the things that are held: the
balance sheet puts each of its lines on one of them.

A posting stands on a node by its category and by the name of an account of that category. So a node of the person's own
is such a name, and a posting on an upper node is one on the category that stands for it, under the name of the node.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID, uuid4

from wealth_book.book import books, words
from wealth_book.book.categories import CATEGORIES, Category
from wealth_book.book.words import Aspect, New, Said
from wealth_book.ledger import AccountType
from wealth_book.platform.database import session
from wealth_book.platform.errors import Invalid, NotFound

NAME_LENGTH = 40
# The sides of the tree: a category of another type is money that only moved, and has no node.
SIDES = {AccountType.INCOME: "income", AccountType.EXPENSE: "expense"}


class Standard(StrEnum):
    HK = "HK"
    US = "US"


@dataclass(frozen=True)
class Upper:
    code: Category  # that a posting on it, or on a node of the person's right under it, is booked as
    account: str  # the name that a posting on the node itself is under


UPPER = {
    "income.revenue": Upper(Category.OTHER_INCOME, "Revenue"),
    "income.investment": Upper(Category.INTEREST, "Investment income"),
    "income.other": Upper(Category.OTHER_INCOME, "Other income"),
    "expense.operating": Upper(Category.OTHER_EXPENSE, "Operating expenses"),
    "expense.finance": Upper(Category.INTEREST_EXPENSE, "Finance costs"),
    "expense.tax": Upper(Category.INCOME_TAX, "Income taxes"),
}

# What each standard calls the levels of what is held and owed, in the order that they stand in. No posting is booked on
# one: the balance sheet says which of them a line stands on (`reporting.tree`).
HELD = {
    Standard.HK: {
        "assets.cash": "cash_and_equivalents",
        "assets.fair_value": "financial_assets_at_fair_value",
        "assets.funds": "fund_investments",
        "assets.investment_property": "investment_property",
        "assets.private": "private_assets",
        "liabilities.financial": "financial_liabilities",
    },
    Standard.US: {
        "assets.cash": "cash_and_equivalents",
        "assets.fair_value": "marketable_securities",
        "assets.funds": "fund_investments",
        "assets.private": "private_assets",
        "liabilities.financial": "financial_liabilities",
    },
}

# What each standard calls the upper nodes of income and spending, in the order that they stand in.
LABELS = {
    Standard.HK: {
        "income.revenue": "revenue",
        "income.other": "other_income",
        "income.investment": "finance_income",
        "expense.operating": "operating_expenses",
        "expense.finance": "finance_costs",
        "expense.tax": "income_tax_expense",
    },
    Standard.US: {
        "income.revenue": "revenue",
        "income.investment": "interest_dividend_income",
        "income.other": "other_income",
        "expense.operating": "operating_expenses",
        "expense.finance": "interest_expense",
        "expense.tax": "income_taxes",
    },
}

_UNDER = {
    Category.SALARY: "income.revenue",
    Category.SALES: "income.revenue",
    Category.INTEREST: "income.investment",
    Category.INVESTMENT_INCOME: "income.investment",
    Category.INTEREST_EXPENSE: "expense.finance",
    Category.INCOME_TAX: "expense.tax",
}


def upper_of(category: Category | None, side: str) -> str:
    """The upper node that a category stands under. Any other, and no category, is under that of its side."""
    return _UNDER.get(category) or ("income.other" if side == "income" else "expense.operating")


@dataclass(frozen=True)
class Node:
    """A node of the person's own."""

    ref: str  # its id
    name: str
    parent: str  # an upper node, a category, or another node of the person's
    category: Category  # that a posting on it is booked as


def _subject(ref: str) -> str:
    return f"category node {ref}"


async def own_nodes(user_id: UUID) -> list[Node]:
    return [
        Node(of.subject.split()[-1], of.value["name"], of.value["parent"], Category(of.value["category"]))
        for of in sorted(await words.holding(user_id), key=lambda of: of.number)
        if of.aspect is Aspect.CATEGORY_NODE
    ]


def nodes(standard: Standard, own: Sequence[Node]) -> list[dict]:
    """The whole tree, a node before those of one level under it, the upper ones as the standard orders them. Each
    says what a posting on it is booked as: none does on a side, or on a level of what is held and owed."""

    def row(ref: str, parent: str | None, kind: str, label: str, category=None, account=None) -> dict:
        return {
            "ref": ref,
            "parent": parent,
            "kind": kind,
            "label": label,
            "category": category,
            "account": account,
        }

    found = [row(side, None, "side", side) for side in (*SIDES.values(), "assets", "liabilities")]
    found += [
        row(key, key.split(".")[0], "upper", label, UPPER[key].code, UPPER[key].account)
        for key, label in LABELS[standard].items()
    ]
    found += [row(key, key.split(".")[0], "upper", label) for key, label in HELD[standard].items()]
    found += [
        row(code, upper_of(code, SIDES[of.type]), "category", code.value, code)
        for code, of in CATEGORIES.items()
        if of.type in SIDES
    ]
    return found + [row(of.ref, of.parent, "own", of.name, of.category, of.name) for of in own]


def _booked_as(parent: str, own: Mapping[str, Node]) -> Category:
    if parent in own:
        return own[parent].category
    if parent in UPPER:
        return UPPER[parent].code
    if parent in Category and CATEGORIES[Category(parent)].type in SIDES:
        return Category(parent)
    raise NotFound("There is no such category")


async def _say(user_id: UUID, said: Sequence[New]) -> None:
    holding = await words.holding(user_id)
    async with session() as db:
        await words.add(db, user_id, words.changes(holding, said), by_person=True)


async def add_node(user_id: UUID, parent: str, name: str) -> Node:
    """A node of the person's own. Its name is one that no other account of its category has."""
    own = {of.ref: of for of in await own_nodes(user_id)}
    category = _booked_as(parent, own)
    name = " ".join(name.split())
    if not name or len(name) > NAME_LENGTH:
        raise Invalid(f"A category has a name of at most {NAME_LENGTH} characters")
    taken = [of.name for of in own.values() if of.category is category]
    taken += [of.account for of in UPPER.values() if of.code is category] + [CATEGORIES[category].account]
    if name.casefold() in {of.casefold() for of in taken}:
        raise Invalid("There is a category of this name there already")
    node = Node(str(uuid4()), name, parent, category)
    value = {"name": name, "parent": parent, "category": category.value}
    await _say(user_id, [New(_subject(node.ref), Aspect.CATEGORY_NODE, value)])
    return node


def _without(said: Said, gone: set[tuple[str, str]]) -> New:
    """A word on what a posting is, said again without the accounts that are gone."""

    def part(of: dict) -> dict:
        return of | {"account": None} if (of["category"], of["account"]) in gone else of

    value = [part(of) for of in said.value] if said.aspect is Aspect.SPLIT else part(said.value)
    return New(said.subject, said.aspect, value, said.reason)


async def remove_node(user_id: UUID, ref: str) -> None:
    """Take a node away, with what is under it. A posting that was on one of them stays in its category, and no longer
    under a name."""
    own = await own_nodes(user_id)
    if ref not in {of.ref for of in own}:
        raise NotFound("There is no such category")
    gone = {ref}
    for of in own:  # in the order that they were added in: a node comes after its parent
        if of.parent in gone:
            gone.add(of.ref)
    names = {(of.category.value, of.name) for of in own if of.ref in gone}
    said = [New(_subject(each), Aspect.CATEGORY_NODE, None) for each in gone]
    holding = await words.holding(user_id)
    said += [_without(of, names) for of in holding if of.aspect in (Aspect.CATEGORY, Aspect.SPLIT) and of.value]
    await _say(user_id, said)
    await books.rebuild(user_id, "answer")
