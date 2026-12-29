# pricing

The exchange rates of a user: what one unit of a currency is in the base currency on a day. A day without a rate takes
the nearest one that has one. Nothing fetches rates yet: a person states them (`PUT /exchange-rates`).

Table: `exchange_rates`. Import from `wealth_book.pricing`: `put_rate`, `stored_rates`, `rate_of`.
