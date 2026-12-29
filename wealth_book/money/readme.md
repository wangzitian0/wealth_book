# money

The value types for money: amounts, currencies, exchange rates, quantities, unit prices and ratios, and how each
one is rounded. It decides nothing about where money goes, and it imports only the standard library.

| Value | Kept as | Rounding |
|---|---|---|
| Amount (`Money`) | as the file prints it; 4 places when stored (`to_money`, `quantize`, `convert`) | half to even |
| Shown amount (`for_display`) | the places of the currency, never stored | half to even |
| `Quantity`, `UnitPrice` | 6 places | half up |
| Percentage (`Ratio.to_percent`) | 2 places | half up |

A `float` or a `bool` never becomes a number here: use `Decimal` or `int`. An amount, a quantity, a unit price and
an exchange rate are finite: `NaN` and `Infinity` are refused. Two currencies never add; `convert` with a given
`ExchangeRate` is the only way from one to the other. Which rate applies on a day is not decided here.

Import from `wealth_book.money`.
