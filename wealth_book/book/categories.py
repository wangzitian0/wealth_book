"""The categories: what each one means, and the account that takes the other side of a movement.

One table. The question to the model is written from it, and so is the account that an entry uses.
"""

from dataclasses import dataclass
from enum import StrEnum

from wealth_book.ledger import AccountType, Nature


class Category(StrEnum):
    SALARY = "SALARY"
    SALES = "SALES"
    GRANTS = "GRANTS"
    INTEREST = "INTEREST"
    INVESTMENT_INCOME = "INVESTMENT_INCOME"
    REFUND = "REFUND"
    OTHER_INCOME = "OTHER_INCOME"
    DINING = "DINING"
    GROCERIES = "GROCERIES"
    TRANSPORT = "TRANSPORT"
    HOUSING = "HOUSING"
    UTILITIES = "UTILITIES"
    SHOPPING = "SHOPPING"
    HEALTHCARE = "HEALTHCARE"
    ENTERTAINMENT = "ENTERTAINMENT"
    TRAVEL = "TRAVEL"
    EDUCATION = "EDUCATION"
    INSURANCE = "INSURANCE"
    FEES = "FEES"
    MEMBERSHIP = "MEMBERSHIP"
    OFFICE = "OFFICE"
    CUSTOMER_RETURNS = "CUSTOMER_RETURNS"
    INTEREST_EXPENSE = "INTEREST_EXPENSE"
    INCOME_TAX = "INCOME_TAX"
    OTHER_EXPENSE = "OTHER_EXPENSE"
    TRANSFER = "TRANSFER"
    CARD_REPAYMENT = "CARD_REPAYMENT"
    LOAN_PRINCIPAL = "LOAN_PRINCIPAL"
    INVESTMENT_TRADE = "INVESTMENT_TRADE"
    CASH_WITHDRAWAL = "CASH_WITHDRAWAL"
    # The row does not say what the money was. A person can.
    TO_CONFIRM = "TO_CONFIRM"


@dataclass(frozen=True)
class Definition:
    meaning: str
    # None: the other side is an own account, or nobody knows it.
    type: AccountType | None = None
    account: str = ""
    nature: Nature | None = None


def _income(meaning: str, account: str) -> Definition:
    return Definition(meaning, AccountType.INCOME, f"Income - {account}")


def _expense(meaning: str, account: str) -> Definition:
    return Definition(meaning, AccountType.EXPENSE, f"Expense - {account}")


CATEGORIES: dict[Category, Definition] = {
    Category.SALARY: _income("pay from an employer: wages, bonuses, commissions, allowances", "Salary"),
    Category.SALES: _income(
        "money received from customers, members or participants: sales, payouts of card terminals and payment "
        "processors, registration and membership fees collected",
        "Sales",
    ),
    Category.GRANTS: _income("donations, grants and sponsorship received", "Grants and Donations"),
    Category.INTEREST: _income("interest earned on deposits or on money lent", "Interest"),
    Category.INVESTMENT_INCOME: _income("dividends, fund distributions and coupons", "Investment"),
    Category.REFUND: _income(
        "money back that no money-out category of the list describes: a reimbursement, tax paid in excess", "Refunds"
    ),
    Category.OTHER_INCOME: _income("income that is stated and that no other category describes", "Other"),
    Category.DINING: _expense("restaurants, cafes, food stalls, food delivery", "Dining"),
    Category.GROCERIES: _expense("food and household supplies to use at home", "Groceries"),
    Category.TRANSPORT: _expense("public transport, taxi, fuel, parking, tolls", "Transport"),
    Category.HOUSING: _expense("rent, management and maintenance charges, repairs", "Housing"),
    Category.UTILITIES: _expense("electricity, water, gas, internet, telephone", "Utilities"),
    Category.SHOPPING: _expense("goods that are not groceries: clothing, electronics, furniture", "Shopping"),
    Category.HEALTHCARE: _expense("medical, dental, pharmacy", "Healthcare"),
    Category.ENTERTAINMENT: _expense("cinema, events, games, media subscriptions", "Entertainment"),
    Category.TRAVEL: _expense("flights, hotels, holiday bookings", "Travel"),
    Category.EDUCATION: _expense("tuition, courses, study materials", "Education"),
    Category.INSURANCE: _expense("premiums, health plan payments", "Insurance"),
    Category.FEES: _expense("bank, card, account, conversion and payment-processing charges, not interest", "Fees"),
    Category.MEMBERSHIP: _expense("club, league, team, tournament and association fees paid", "Memberships"),
    Category.OFFICE: _expense(
        "postage, printing, software, websites, professional and business services", "Office and Services"
    ),
    Category.CUSTOMER_RETURNS: _expense(
        "money given back to customers: deposits returned, collections returned or reversed, chargebacks",
        "Customer Returns",
    ),
    Category.INTEREST_EXPENSE: _expense("interest paid on a loan, mortgage, overdraft or card balance", "Interest"),
    Category.INCOME_TAX: _expense("tax paid on income", "Income Tax"),
    Category.OTHER_EXPENSE: _expense(
        "an expense whose purpose is stated and that no other category describes", "Other"
    ),
    Category.TRANSFER: Definition(
        "money moved between the owner's own accounts, only when the text itself shows that the other side is the "
        "owner's own"
    ),
    Category.CARD_REPAYMENT: Definition(
        "payment of the bill of the owner's own credit card: money out of a bank account, also to a card whose "
        "statements are not among the accounts, and money into the card, where it reads like 'payment, thank you'"
    ),
    Category.LOAN_PRINCIPAL: Definition(
        "the amount of a loan or mortgage itself, borrowed or paid back; its interest is not principal",
        AccountType.LIABILITY,
        "Loans Payable",
        Nature.LOAN,
    ),
    Category.INVESTMENT_TRADE: Definition(
        "buying or selling an investment: shares, fund units, bonds, wealth products",
        AccountType.ASSET,
        "Investments",
        Nature.INVESTMENT,
    ),
    # Booked as spending to confirm until a person says where it went; a note of what cash paid is taken out of it.
    Category.CASH_WITHDRAWAL: Definition(
        "cash taken out of the owner's own account, at a machine or a counter, to be spent later"
    ),
    Category.TO_CONFIRM: Definition(
        "the text does not say what the money was for: a cheque number, 'deposit', 'wire', 'miscellaneous', or only "
        "the name of a person"
    ),
}


class Heading(StrEnum):
    """The fixed lines of the income statement: every category stands under one, and a person adds none."""

    OPERATING_INCOME = "operating_income"
    INVESTMENT_INCOME = "investment_income"
    OPERATING_EXPENSE = "operating_expense"
    OTHER_EXPENSE = "other_expense"


_APART = {
    (Category.INTEREST, True): Heading.INVESTMENT_INCOME,
    (Category.INVESTMENT_INCOME, True): Heading.INVESTMENT_INCOME,
    (Category.INTEREST_EXPENSE, False): Heading.OTHER_EXPENSE,
    (Category.INCOME_TAX, False): Heading.OTHER_EXPENSE,
}


def heading_of(category: str | None, income: bool) -> Heading:
    """Of a line of income, or of spending. What is not said to be apart is of the running of the household."""
    return _APART.get((category, income), Heading.OPERATING_INCOME if income else Heading.OPERATING_EXPENSE)


#: The text itself says that both sides are the owner's.
OWN_MOVE = frozenset({Category.TRANSFER, Category.CARD_REPAYMENT})


def fits(category: Category, money_in: bool) -> bool:
    """Income needs money in. Spending is money out; money in with a spending category is money given back, and lowers
    that spending. Everything else goes either way."""
    return money_in or CATEGORIES[category].type is not AccountType.INCOME
