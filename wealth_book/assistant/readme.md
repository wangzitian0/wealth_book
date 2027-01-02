# assistant

The chat: a person asks about their own money in plain words, and a model answers from what its tools read of the books
of that person. It is a way to query all of the data, also what no page can show at once.

`POST /chat` takes a question and gives the reply as it is written. The model has the instructions of `chat.py`, the
last 20 messages of the conversation, the question and these tools:

| Tool | What it reads |
|---|---|
| `get_balance_sheet` | what is owned and owed at the end of a day, a line for each account |
| `get_income_statement` | income and spending of a period, by category and by month |
| `get_cash_flow` | where the money of the bank accounts came from and went to |
| `get_holdings` | the securities held at the end of a day |
| `get_statements_overview` | the uploaded files: read or not and why, and for each account of a file its balances and whether its rows reach them |
| `get_open_points` | what is still to confirm |
| `get_accounts` | every account, also one made by hand with nothing on it: its name, kind, balances and typed opening balance |
| `search_transactions` | the movements of money, by words, direction, category, days and amounts, or only the typed ones; how many match and their totals, and a part of them |
| `get_payer_history` | each payer with all of its payments by day, and how far the books reach |
| `propose_change` | nothing: it puts a change to one movement, a category, a remark, a split, a merge, a strike or an undo, under the answer |
| `read_skill` | the instructions of a skill |

Every payment that a tool lists, in a search, a payer history, an open point or a proposal, says on which line of the
income statement it is counted and with how much, or that it is in neither spending nor income: from the entries that
the statement adds up, so the model does not infer it from the category.

Where something can be done, a tool says where (`handle_on`): the page of what is open for what `open_points` lists,
else the audit for a transaction that the audit marks (`book.needs_look`). A payment that is listed in a search or a
payer history, and a line of a report that is to confirm, say it. The model offers a change only as a card that
`propose_change` made.

Each movement names the own accounts that it went through, by the names that the person gave them. Spending and income are what the income statement counts; money that only moved between what the person owns or owes, a
loan repaid or an investment bought among it, is apart. What a person typed
is part of the books, so the tools show it. A typed entry is a movement for each income and
spending of it, with the accounts that it went through, and, where money moved between own accounts, a movement for what
each of those gave or got; an investment bought or a loan repaid is one movement out, with that category, as the row of
a bank reads; a row of a file that the entry stands for is not listed beside
it, and its words still find the entry. A voided entry is not shown.

The accounts and the movements are counted as the reports count them. What a person typed of a trade or a dividend can
make the reports count income or spending that no row says: the gain or loss of a sale, and the tax withheld from a
dividend. The movements have each of those as one of its own, marked as worked out by the app and on the side where the
income statement counts it (a loss is income below zero), and the balances of the
accounts have the cost of what was sold taken out, not what the sale brought.

The tools write nothing, and each one reads for the user who asks. A proposal is done only when the person confirms
it on its card, which calls the same API as the transaction page. The figures are those of the reports: the
code adds them up, and the model is told to take them as they are. Every amount of money is given as the pages show it,
to the places of its currency, half away from zero; a total is the report's own, rounded, not a sum of rounded parts. The text of a row goes to the model with email
addresses and account numbers masked.

A password, PIN, OTP, CVV or key that is named as one, a run of 12 digits or more and the groups of a card number are
`[REDACTED]` in a question before it is kept or sent to the model, and in a reply as it is written. Amounts and days
stay. Code finds them by their shape: a secret that is not named as one rests on the instructions of the model.

A tool gives each category, each account and label that the app made, and each kind of account or of open point in the
words of the pages, in the language of the reply, and never a code of the books; the instructions name the pages the
same way. A code stands only in the arguments of a tool. The words are those of
`frontend/src/i18n/messages/<language>/names.json`, one file for each language, which the server image takes too.

A report gives one line for each name, its amount in the base currency, and what it is made of where some of it was
paid in another money. A search gives one total of all currencies for each way too, so that no answer adds across
currencies itself.

Money of several currencies is compared by what it is worth in the base currency, at the rate that it is booked with or
the rate of the books for its day: the largest movements and payers come first by that value, and each is given in both.
Where no rate is known it has no such value, is listed last, and the currency is named.

A reply is in Chinese when the question has Chinese characters, else in English, and ends with "The above analysis is
for reference only." or "以上分析仅供参考。".

## What stands under an answer

The answer keeps links to the pages that show what it was made from: the page of each tool that gave something back, for
a report over the days that the tool read, each page once. An answer from the books also says how much is open, with the
way to the to-do list. The code makes the links from the tools that ran, not from the words of the question or of the
reply, so an answer that read nothing has none.

An answer also keeps **cards**: its figures as data, which the page draws and names in the language of the reader. The
code makes them from what the tools gave back, never from the words of the reply (`cards.py`), at most four:

| Card | From |
|---|---|
| one figure, with the page that it comes from | the balance sheet (net worth), the cash flow, the income statement where the model says that spending, income or the profit was asked for, a search that adds up one way in one currency |
| chart | income and spending by month of any other income statement, or several holdings |
| transaction with its lines | a search that found one transaction whole |
| what is missing, with one button | no records for the days, files that could not be read, what is open |

A proposal is shown as a card too.

A question and its answer are kept together, once the answer is complete. A question that got no answer is not kept.
`/chat/sessions` lists the conversations, reads one and deletes one. A purge of a file removes each conversation that
names something of it.

## Skills

A skill is a file of `skills/`: how to look at the books for one kind of question. The instructions name each with its
first line, and the model reads it before it answers such a question.

| Skill | Answers |
|---|---|
| `recurring_payments` | which subscriptions and other payments come back, what they cost, what changed |
| `unusual_payments` | what stands out, was charged twice or may be wrong |

The model judges this from the payer history: the code has no rule for what comes back or what is unusual. So a skill
says what a guess is, and the app flags nothing by itself. A new skill is a new file.

Import from `wealth_book.assistant`: `ask`, `conversations`, `turns`, `delete`, `forget`, `Conversation`, `Turn`.
