"""What money refuses. Each error is also the matching built-in error."""


class MoneyError(Exception):
    """The base of every error of this package."""


class FloatNotAllowedError(MoneyError, TypeError):
    """A number is not a Decimal or an int: a float or a bool, for example."""


class InvalidCurrencyError(MoneyError, ValueError):
    """A code is not an ISO 4217 currency."""


class CurrencyMismatchError(MoneyError, ValueError):
    """Two currencies met without a conversion."""


class InvalidExchangeRateError(MoneyError, ValueError):
    """An exchange rate is not finite and above zero."""


class InvalidUnitError(MoneyError, ValueError):
    """A unit is not a word."""


class UnitMismatchError(MoneyError, ValueError):
    """Two units met."""


class UndefinedRatioError(MoneyError, ZeroDivisionError):
    """A ratio or a unit price was asked of a zero whole."""
