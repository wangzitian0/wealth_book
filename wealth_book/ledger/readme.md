# ledger

Accounts, the transactions of the books and their lines. It owns three decisions: whether a transaction balances, which
stored transaction each entry that was just worked out is, and what the balance of an account is.
`moved` says what one transaction did to a person's own accounts (what they have and owe, not money on its way), and
whether it was only between them: money that reached another own account through the money in transit, as between the
rows of two files, or with no line of income, spending or capital. Else its amount is what the bank and card accounts
gained or lost.

- A transaction is one real event. A transfer between own accounts has two sides, each with its own day, memo and
  source. Each side balances: an entry is refused when the debits and credits of one side differ by more than 0.01, in
  the base currency, and for a line that has no exchange rate, in its own currency. Nothing is stored then.
- Only `book` writes, with all it worked out. An entry is the stored transaction with which it shares the most: a row;
  then what a row says of a file, word for word; then the id that its content gives; then all but one of what a row
  says, or its line in a file with one of its figures. So a transaction keeps its id when a second file words it
  otherwise, when a file is read again, and when a file is taken away and uploaded again. What a person typed is known
  by the id of their record alone.
- Nothing stored of a transaction is rewritten. A change appends a version with the `evidence` that it rests on, and an
  audit says what made it. A transaction that no entry is gets a last version that says it is gone, and, where another
  one took its rows, which.
  A purge of a file is the one exception (`forget`): the states that rest on it are removed, and whole each
  transaction that the books have no more.
- `journal` and `entries` give each side of a transaction as one entry with the id of the transaction.
- A balance is above zero on the side by which its type grows: assets and expenses with debits, the rest with
  credits. So what a card is owed is above zero.
- A line keeps its own currency and, where one is stored, its rate to the base currency.
- An account has a type and, where that does not say enough, a nature (`Nature`): what it holds or what it is owed for.

Tables: `accounts`, `transactions`, `transaction_versions`, `journal_lines`, `transaction_evidence`, `audits`. Import
from `wealth_book.ledger`: `record`, `forget`, `accounts`, `entries`, `journal`, `transaction`, `balanced`, `differences`,
`base_amount`, `sign`, `moved`.
