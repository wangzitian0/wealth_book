"""How the outside speaks to the app: routes, shapes, status codes and the error body."""

from wealth_book.api import (
    books,
    chat,
    contract,
    drills,
    exports,
    files,
    packages,
    portfolio,
    records,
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
    drills.router,
    exports.router,
    exports.takeout_router,
    packages.router,
    chat.router,
    valuations.router,
    portfolio.router,
    records.router,
    contract.router,
]
