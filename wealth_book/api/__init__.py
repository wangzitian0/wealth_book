"""How the outside speaks to the app: routes, shapes, status codes and the error body."""

from wealth_book.api import (
    books,
    cash_bridge,
    chat,
    contract,
    drills,
    exports,
    files,
    packages,
    portfolio,
    reports,
    rows,
    settings,
    tags,
    transactions,
    valuations,
)

routers = [
    settings.router,
    files.router,
    rows.router,
    books.router,
    transactions.router,
    tags.router,
    reports.router,
    cash_bridge.router,
    drills.router,
    exports.router,
    exports.takeout_router,
    packages.router,
    chat.router,
    valuations.router,
    portfolio.router,
    contract.router,
]
