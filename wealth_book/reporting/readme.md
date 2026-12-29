# reporting

Balance sheet, income statement and cash flow statement in the base currency. They add up the entries of the books
and search for nothing: what is a transfer or one event is `book`'s word. They write nothing.

## The three reports

- **Balance sheet** of a day: a line for each account and currency. Assets and liabilities are taken at the rate of
  that day, equity at the rate it was booked with, and net income at the mean rate since the books began.
  `unrealized_fx_gain_loss` and `cta_adjustment` are what those rates differ by, so
  assets = liabilities + equity + net income + the two.
- **Income statement** of a period: a line for each category and currency, at the mean rate of the period, and
  `trends` month by month. A period with no rate inside takes that of its end, and `fx_warnings` says so.
- **Cash flow** of a period: cash is the bank accounts and the money on its way between them. A movement is operating,
  investing or financing by its other side: cards, loans and own accounts outside these books are financing,
  investments and their income are investing, the rest is operating. Under `personal_hkfrs_like` interest earned is
  investing and interest paid is financing. A balance that a file states is no movement. `fx_effect` is what the
  rates did: to the cash that was held, and between the two sides of an exchange.

## What is not certain

A line has `confirmed: false` where the books do not know what it is. A currency without any rate keeps its lines,
with `amount` 0 and its own `native_amount`; it is in no total, and `fx_warnings` names it.

Import from `wealth_book.reporting`: `load`, `balance_sheet`, `income_statement`, `cash_flow`, `Books`.
