# ledger

Accounts, the transactions of the books and their lines. It owns three decisions: whether a transaction balances, which
stored transaction each entry that was just worked out is, and what the balance of an account is.

- A transaction is one real event. It balances on each of its days: an entry is refused when the debits and credits of
  one day differ by more than 0.01, in the base currency, and for a line that has no exchange rate, in its own
  currency. Nothing is stored then. Only a transfer between own accounts has two days.
- Only `book` writes, with all it worked out. An entry is the stored transaction with which it shares the most: the id
  that its content gives, then a row, then what a row says of a file, then a place in a file. So a transaction keeps its
  id when a second file words it otherwise, when a file is read again, and when a file is taken away and uploaded again.
- Nothing stored of a transaction is rewritten. A change appends a version with the `evidence` that it rests on, and an
  audit says what made it. A transaction that no entry is gets a last version that says it is gone, and, where another
  one took its rows, which. A typed entry carries the id of the person's record.
- `journal` and `entries` give what a transaction has on each day as one entry with the id of the transaction.
- A balance is above zero on the side by which its type grows: assets and expenses with debits, the rest with
  credits. So what a card is owed is above zero.
- A line keeps its own currency and, where one is stored, its rate to the base currency. A line that a person typed
  may also keep what they said the cash of it was (`cash_flow_type`).
- An account has a type and, where that does not say enough, a nature (`Nature`): what it holds or what it is owed for.

Tables: `accounts`, `transactions`, `transaction_versions`, `journal_lines`, `transaction_evidence`, `audits`. Import
from `wealth_book.ledger`: `record`, `accounts`, `entries`, `journal`, `transaction`, `balanced`, `differences`,
`base_amount`, `sign`.
