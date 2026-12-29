# pricing

The exchange rates of a user: what one unit of a currency is in the base currency on a day.

- A day of a row or of a report that has no rate in the week before it is asked of Yahoo Finance's daily chart
  (`FX_URL`), before the books or the report are worked out. So nobody has to state a rate.
- A person can state one (`PUT /exchange-rates`). Of a currency with a stated rate, only the stated ones count.
- A day without a rate takes the nearest one that has one. A period takes the mean of its days.
- Where the provider does not answer and no rate is stored, the currency has none. The books keep its amounts in
  itself, and the reports list them and put them in no total.

Table: `exchange_rates`. Import from `wealth_book.pricing`: `put_rate`, `fetch_missing`, `stored_rates`, `rate_of`,
`average_rate`.
