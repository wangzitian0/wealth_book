# pricing

What a unit is worth: the exchange rates of a user, one unit of a currency in the base currency on a day, and the
prices of securities.

## Prices

- A statement says what a unit was worth on its day. A person can state a newer one (`PUT /prices`): the latest
  stated price up to the day of a report wins when its day is not before the day of the list, and then the value is
  the units times it.
- Without a stated price the value is the printed one, else units times the printed price, else none.
- No price is asked of a market.

## Exchange rates

- A day of a row or of a report that has no rate in the week before it is asked of Yahoo Finance's daily chart
  (`FX_URL`), before the books or the report are worked out. So nobody has to state a rate.
- A person can state one (`PUT /exchange-rates`). Of a currency with a stated rate, only the stated ones count.
- A rate stored the other way round, as before a change of the base currency, serves turned round (1 divided by it,
  six places) on a day that has none of its own.
- A day without a rate takes the nearest one that has one. A period takes the mean of its days.
- Where the provider does not answer and no rate is stored, the currency has none. The books keep its amounts in
  itself, and the reports list them and put them in no total.

Tables: `exchange_rates`, `prices`. Import from `wealth_book.pricing`: `put_rate`, `fetch_missing`, `stored_rates`,
`rate_of`, `average_rate`, `put_price`, `stated_prices`, `worth`, `printed_value`.
