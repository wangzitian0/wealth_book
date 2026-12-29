"""How the outside speaks to the app: routes, shapes, status codes and the error body."""

from wealth_book.api import auth, books, files, rows, settings

routers = [auth.router, settings.router, files.router, rows.router, books.router]
