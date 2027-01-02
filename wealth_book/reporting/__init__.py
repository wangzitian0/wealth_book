"""How the reports are laid out. They add up the entries of the books and guess nothing."""

from wealth_book.reporting.allocation import allocation
from wealth_book.reporting.assets import MONEY_KINDS, Records, assets, one_asset
from wealth_book.reporting.balance_sheet import balance_sheet, unbalanced
from wealth_book.reporting.books import Books, in_base, in_words, load, period_of, sums
from wealth_book.reporting.cash_flow import cash_bridge, cash_flow
from wealth_book.reporting.exchange_rates import exchange_rates
from wealth_book.reporting.holdings import holdings, security_lines
from wealth_book.reporting.income_statement import counted_lines, income_statement
from wealth_book.reporting.net_worth import By, buckets, net_worth, points_of
from wealth_book.reporting.open_points import open_points
from wealth_book.reporting.overview import first_day, overview
from wealth_book.reporting.package import (
    ReportPackage,
    as_csv,
    as_zip,
    current_reports,
    current_status,
    forget,
    keep,
    package,
    packages,
    report_csv,
)
from wealth_book.reporting.performance import performance
from wealth_book.reporting.quality import quality
from wealth_book.reporting.series import series
from wealth_book.reporting.settlement import Settled, of_transaction, repayments
from wealth_book.reporting.tag import tag_statement
from wealth_book.reporting.trace import behind
from wealth_book.reporting.unstated import is_unknown
from wealth_book.reporting.view import books_for, view_currencies

__all__ = [
    "Records",
    "Books",
    "By",
    "ReportPackage",
    "Settled",
    "as_csv",
    "as_zip",
    "assets",
    "allocation",
    "balance_sheet",
    "behind",
    "buckets",
    "books_for",
    "cash_bridge",
    "cash_flow",
    "counted_lines",
    "current_reports",
    "current_status",
    "forget",
    "exchange_rates",
    "first_day",
    "holdings",
    "in_base",
    "in_words",
    "is_unknown",
    "income_statement",
    "keep",
    "load",
    "net_worth",
    "of_transaction",
    "one_asset",
    "MONEY_KINDS",
    "open_points",
    "overview",
    "package",
    "packages",
    "performance",
    "period_of",
    "points_of",
    "quality",
    "repayments",
    "report_csv",
    "security_lines",
    "series",
    "sums",
    "tag_statement",
    "unbalanced",
    "view_currencies",
]
