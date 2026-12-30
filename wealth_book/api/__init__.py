"""How the outside speaks to the app: routes, shapes, status codes and the error body."""

from wealth_book.api import auth, books, chat, exports, files, packages, portfolio, reports, rows, settings, valuations

routers = [
    auth.router,
    settings.router,
    files.router,
    rows.router,
    books.router,
    reports.router,
    exports.router,
    packages.router,
    chat.router,
    valuations.router,
    portfolio.router,
]
