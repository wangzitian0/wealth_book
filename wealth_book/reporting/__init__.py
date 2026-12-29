"""How the reports are laid out. They add up the entries of the books and guess nothing."""

from wealth_book.reporting.allocation import allocation
from wealth_book.reporting.balance_sheet import balance_sheet, unbalanced
from wealth_book.reporting.books import Books, books_for, load, period_of, sums
from wealth_book.reporting.cash_flow import cash_flow
from wealth_book.reporting.holdings import holdings
from wealth_book.reporting.income_statement import income_statement
from wealth_book.reporting.open_points import open_points
from wealth_book.reporting.overview import first_day, overview
from wealth_book.reporting.package import ReportPackage, as_csv, as_zip, current_reports, keep, package, packages
from wealth_book.reporting.performance import performance
from wealth_book.reporting.quality import quality
from wealth_book.reporting.trace import behind

__all__ = [
    "Books",
    "ReportPackage",
    "as_csv",
    "as_zip",
    "allocation",
    "balance_sheet",
    "behind",
    "books_for",
    "cash_flow",
    "current_reports",
    "first_day",
    "holdings",
    "income_statement",
    "keep",
    "load",
    "open_points",
    "overview",
    "package",
    "packages",
    "performance",
    "period_of",
    "quality",
    "sums",
    "unbalanced",
]
