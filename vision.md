# wealth_book: goal and design

This page is the top-level design, and it is fixed. A fault in one place becomes an issue and is patched there. A reason to change this page is talked over with the owner first, as a whole.

## Goal

**Upload a pile of files, get right reports. Spend more tokens, get reports that are more right.**

- The files are statements of all accounts of one household or one small organisation: banks, cards and brokers, as PDF, picture or CSV, in any order, with days in common.
- The reports are one set of books: balance sheet, income statement, cash flow and holdings.
- The first pass gives reports. Nobody has to press a button or answer a question for them.

Work that does not serve this waits.

## Four steps, one way

| Step | Reads | Writes |
|---|---|---|
| 1. Reading | one file | **Source rows**: every line of the file, with its own ID, and the balances and holdings that the file prints |
| 2. Resolution | the rows of all files | **Resolutions**: which account a file is of, which rows are one event, which two events are one transfer between own accounts |
| 3. Accounts | the events | **Words**: what the model or a person said of a payer, a row or a transaction; and one balanced **transaction** for each event, one for the two sides of a transfer |
| 4. Reports | the transactions, prices and rates | Nothing. They add up |

A source row is added, never merged and never edited. Steps 2 and 3 are worked out again from all rows, what a person typed and the words each time, so there is nothing in them to repair: a better rule or a new file gives the right books, in any order of upload, and keeps what a person said.

What is worked out is then matched to the transactions that are stored, by the rows that both rest on. So a transaction keeps its identity and its history while files are added, read again or taken away. Nothing stored of a transaction is rewritten: a change adds a state to it, with what made it.

A word is added and never overwritten, and a person's latest one holds over the model's. It is kept under what the
movement says, so it holds when the file is read or uploaded again, and it can be taken back.

What no row says is booked and marked `to confirm`. It never stops a report.

## What a person can do

Say what a transaction is, split it, put two together or take one out again, correct a figure that was read wrong,
strike out what is not real, add what a receipt said, merge two accounts that are one, and take any of it back. Each is
a word, so it holds when the files are read again. Taking back only the step clicked leaves the later ones; where they
would lose what they were done on, the person is asked first. The chat can propose a change and writes nothing until the
person confirms it. The pages are in English and in Chinese.

## Which amount counts

A statement line, a receipt and a note that a person typed are evidence; money is counted once, on the transaction.
For each amount, the strongest evidence decides: a person's correction, then a statement line, then a receipt, then a
note. A statement whose rows reach its printed balance is all the money of its account on its days, so a note or a
receipt there is attached to a line or waits for the person, and adds nothing until then. A line decides the amount and
the day; the note keeps what the money was for.

The design is accepted when the scenarios in `tests/journeys/test_acceptance.py` run.

## Days without a statement

A person notes what they remember, to the day or to the month, and may note what an account changed by over months.
What the records do not add up to is **unexplained**: worked out each time, never typed in, and shown by all three
statements. Money moved between own accounts is in none of them. A security is its units times their price: units that
no record paid for are unexplained, and only a change of price is a change in value.

## Money in other currencies

A day is priced by the last close before it, for a currency and for a security alike. What a rate or a price then does
to what is already owned goes by what it is: money and debts to exchange gain, securities and let property to fair value,
an own home to other comprehensive income. One account number that keeps several currencies is one balance for each.

## Which day a report takes

Spending is of the day that it was spent; the cash flow is of the day that money moved, under the labels of what it
paid for. A card is therefore spent in the income statement when it is used, and reaches the cash flow when it is
paid: the oldest debt first. This is worked out when it is read and stored nowhere.

## One owner for each decision

A package exists because it owns a decision. A second place that takes the same decision is a defect, even when both give the same answer today.

| Decision | Owner |
|---|---|
| What does the file say? | `extraction` |
| Which own account is this file of? Which rows are one event? Which events are one own transfer? | `book` |
| What is this payer? Which account does it go to? | `book` (one list of categories) |
| What did a person say? | `book` (a person's latest word wins) |
| What should a person look at next? | `book` (one list, most money first) |
| Does a transaction balance? Which one is it? What is the balance of an account? | `ledger` |
| What is held, in units? | `portfolio` |
| What is a unit worth? What is the rate of a day? | `pricing` |
| How is it laid out? | `reporting` |

The other packages carry these and decide nothing about money.

## More tokens, more right

One loop, run after the first pass and only while there is budget:

1. Take the largest amount that is not certain: a statement whose rows do not reach its printed balance, or a payer to confirm.
2. Get **more evidence** for it. Read the page again, larger. Read what the row leaves out: the picture of the cheque, the deposit slip, the other pages of the same file.
3. Write a source row or a word, like the first pass does. The books follow.
4. Stop when the budget is spent or when a round gains nothing.

Thinking longer over the same rows is not evidence. What does help is to look at the same evidence in another way: read a page whole and cut down to its pictures, and judge a payer more than once, each time without the other answers.

## What is measured

The [four numbers](AGENTS.md#main-line), on real public statements against the reports that their owners published. They are shown, not enforced. The household book asks the same of an invented household with many accounts. Any other check that asks the same question is merged into these two.

## How to choose

1. A right number comes before more kinds of files.
2. The model reads and judges, because that needs generalisation. Code owns every sum: `Decimal`, balanced, the same input gives the same output.
3. What a source said is never changed. What was worked out from it always can be.
4. Bend and mark it, do not stop. What the code may refuse is in [AGENTS.md](AGENTS.md#what-the-code-may-refuse).
5. Delete a special case before you guard it. Simple beats complete.
6. Machine time is cheap, the person's attention is not.
7. Data stays with the person: self-hosted, and no weak link far worse than the rest. A statement page may go to a trusted model.
8. A running system reports its own faults. An alarm that nobody can act on is a fault.

## Not this

A regulated filing, an audit opinion, tax or investment advice, a budgeting app on bank connections, automated trading.
