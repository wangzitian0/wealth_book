"""The errors of the app. A message is shown to the caller."""


class AppError(Exception):
    """The base of the errors below."""


class NotFound(AppError):
    """There is no such thing, or it belongs to another user."""


class Conflict(AppError):
    """What is asked clashes with what is already there."""


class Invalid(AppError):
    """The request names or holds something that cannot be."""


class TooLarge(AppError):
    """An upload is over its size bound."""


class Unauthorized(AppError):
    """Nobody is signed in."""


class Forbidden(AppError):
    """Who is asking is known, and may not ask this from where they ask."""


class Unavailable(AppError):
    """A service that the app needs does not answer."""
