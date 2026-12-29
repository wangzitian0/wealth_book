# ledger

Accounts, journal entries and journal lines. It owns two decisions: whether an entry balances, and what the balance of
an account is.

- An entry is refused when its debits and credits differ by more than 0.01: in the base currency, and for a line that
  has no exchange rate, in its own currency. Nothing is stored then.
- Only `book` writes. The accounts and entries of a user are derived, so they are replaced as a whole. The same rows
  give the same ids. An entry that a person typed carries the id of their record, and says that it is typed.
- A balance is above zero on the side by which its type grows: assets and expenses with debits, the rest with
  credits. So what a card is owed is above zero.
- A line keeps its own currency and, where one is stored, its rate to the base currency.

Tables: `accounts`, `journal_entries`, `journal_lines`. Import from `wealth_book.ledger`: `replace`, `accounts`,
`entries`, `journal`, `balances`, `balanced`, `differences`, `base_amount`, `sign`.
