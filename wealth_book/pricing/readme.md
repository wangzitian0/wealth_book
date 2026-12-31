# pricing

What a unit is worth: the exchange rates of a user, one unit of a currency in the base currency on a day, the
prices of securities, and what a person types that other things are worth.

## Fetching can be turned off

`fetch_prices` of the settings, on unless a person turns it off. Off, no rate is asked of the market and the daily
job asks no price for that user: the reports use what statements print, what a person states and what was stored
before. `POST /prices/fetch`, which a person asks for by itself, still asks.

## Typed values

- What no statement says - property, a loan, a pension, restricted stock - a person types (`PUT /valuations`): a kind,
  a name, a day and a value, and if wanted what it was worked out from.
  It can keep the evidence too: `source`, what says the value and where in it, and `evidence_sha256`, the SHA-256 of
  that document. The document is not sent; both are shown with the value and in the entry behind a report line.
- A thing is its kind and its name, in capitals or not. Its newest value up to the day of a report counts, so it holds from its day until
  a newer one. Typed again for the same day it is corrected; a value of zero says the thing is gone.
- The kind says whether it is a thing of the person or owed, and whether it can be had: liquid, restricted or
  illiquid. Restricted stock, options and pensions are restricted.
  A let property has a kind of its own: what it changes by is profit, and what a home of one's own changes by is not.

## Prices

- A statement says what a unit was worth on its day. A person can state a newer one (`PUT /prices`), and the app
  asks the market for one (Yahoo Finance's daily chart, at `FX_URL`): of what is held in units, when the worker starts
  and then once a day, and when it is told to (`POST /prices/fetch`). It keeps the last close of the week.
- The latest price up to the day of a report wins over the list when its day is after the day of the list; a price
  that a person states wins on the day of the list too. Then the value is the units times it.
- Without such a price the value is the printed one, else units times the printed price, else none.
- The market is asked for a symbol that reads like a ticker, and a Hong Kong number as `.HK`, never by the name of a
  security. A quote is taken only in the currency of the list that holds the security: one in another, such as `GBp`
  for pence, is of another listing.

## Exchange rates

- A day of a row or of a report that has no rate in the week before it is asked of Yahoo Finance's daily chart
  (`FX_URL`), before the books or the report are worked out. So nobody has to state a rate.
- A person can state one (`PUT /exchange-rates`). Of a currency with a stated rate, only the stated ones count.
- A rate stored the other way round, as before a change of the base currency, serves turned round (1 divided by it,
  six places) on a day that has none of its own.
- A day without a rate takes the nearest one that has one. A period takes the mean of its days.
- Where the provider does not answer and no rate is stored, the currency has none. The books keep its amounts in
  itself, and the reports list them and put them in no total.

Tables: `exchange_rates`, `prices`, `valuations`. Import from `wealth_book.pricing`: `put_rate`, `fetch_missing`,
`stored_rates`, `rate_of`, `average_rate`, `put_price`, `fetch_prices`, `fetch_close`, `stored_prices`, `worth`, `printed_value`, `put_valuation`,
`delete_valuation`, `stated_valuations`, `latest_valuations`, `KINDS`, `Kind`, `Basis`, `Liquidity`, `Valuation`.
