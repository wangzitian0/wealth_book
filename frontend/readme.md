# frontend

The web pages: Next.js with React, Tailwind and TanStack Query. A person signs in, drops statement files, reads
the balance sheet, the income statement, the cash flow statement and the holdings, sees what each figure is made of
and what is still open, records money paid or got, types what things are worth that no file says, asks the assistant
about it all, takes all of it away again, and chooses the currency of the reports. The pages show what the server says and do no money arithmetic, but for what is left of an amount while a split of it
is typed. Every page is in English or
in Chinese: as the browser asks, until a person chooses one on the sign-in or the preferences page. The words are in
`src/i18n/messages`, one module for each area in each language, and the type check holds the two to the same keys. What
the server writes itself, as an error, a note of a report or the name of an account, is in English.

| Page | What it does |
|---|---|
| `/login` | sign in, or create the first account |
| `/files` | drop many files, or take a picture on a phone; each is named with its stage, or with why it failed, and can be read again or deleted; a file that is read shows the opening and closing balance of each account and currency of it, and whether its rows add up to them; a locked PDF asks for its password; a file that names no currency or no account asks for it, and the answer books it; an account, a currency, a bank (from the ones that the files name and the usual ones, or any other) or a note can be said with an upload or a new reading, and with a new reading also words that the file prints and pages to look at closely. A file that is read says how many rows it has, the days that it is of and by how much it is off. The files can be shown by what they need (in progress, to act on, done) and ordered by upload or by period. The original of every file opens and downloads, read or not. A deleted file is listed below, and is restored, or deleted for good after a question |
| `/coverage` | Coverage: a grid of accounts by months; a month that is missing opens the upload. Below, for each account, how old the latest file is, the balance that it ends with and the days that no file covers or that two show |
| `/rows` | Rows: every line of every statement, grouped by category, account, counterparty, file or state (counted, listed twice, receipt, struck out, read wrong, not in the books yet); a line opens its file |
| `/files/[id]` | one file: its stage or why it failed, its original, its pages beside what was read on a wide screen and above it on a narrow one, and what was read from it, account by account: institution, number, account of the books, period, printed balances, whether the rows reach them, the rows and the holdings. Each row in the books has its category, the other side of a transfer and what the person said, and is corrected there; a word is given as it is chosen, for every row of the payer or for one row. Every attempt to read it is listed with what it found. An entry that was typed, a row of a transaction and a file in the open list lead here |
| `/transactions` | Audit: the transactions of a month, or of all time, by day, each with what it was, what money moved between, how that was decided and how many rows it rests on. Those that want a look, those that a person changed and those that rest on several rows can be shown alone; how many were looked at is counted. On a wide screen the list stands beside the transaction that is open, the first of it before one is chosen |
| `/transactions/[id]` | one transaction: what it was for, why the books say so (with the model's own few words where its word decides) and, where it wants a look, why, with one button for that: restore it, open the statement, choose a category, answer what a waiting note is, or Looks right. What it rests on is folded; what else can be done with it, and what was done, with its undo, is in a menu. It shows what a payment of a card paid, and when a purchase on it was paid; its category is changed, for this one or for every movement of the payer, or it is split over several; each row it rests on, with its file and line, has its amount or day put right, is struck out and restored, or is taken out into a transaction of its own, or has a receipt or a remark added that counts no money; another transaction of the month around it is put into this one; two rows that are no transfer are said to be so; its label of each group is shown and chosen; what a person changed is listed and each change can be taken back, after a question where later changes depend on it; it is marked as looked at. A transaction of notes has the same actions; to each a photo is added, and the money of a withdrawal goes to a cash account, which can be made there |
| `/cash-flow` | Cash flow of a month, a quarter or a year, by the labels of a group chosen at the top: each label with what came in less what went out, as a tree of the same kind, down to the transactions; below, the cash at the start and at the end and what else changed it, and the CSV |
| `/classification` | Classification: what the model judged again, with undo; the payees that nobody has said a word on, what nobody could sort first, each accepted with one tap or given another category; the rules that this made, with undo; the trees of labels, with how many transactions each files and whether a group takes several; the category tree, under any node of which a person makes their own categories and removes them |
| `/todo` | To do: the months that no file holds, with the way to upload them; what is open, each with one button that opens its answers there or leads to the page that it names: files that could not be read, the currency and account that files do not name, money that no row explains, receipts that no statement lists, with the choice of the account that paid, notes that wait, accounts of unknown kind and securities without a price; the payers that nobody knows, judged once each; notices of what the app did on its own (money that two records say and that counts once, and the transfers of the latest month that it matched), which leave when the transaction is marked as looked at; and all payers, where an answer is changed or taken back and the model asked to judge them again. Choices are saved together and kept while the tab is open. The bell at the head of every page leads here and counts what is to do |
| `/assets`, `/assets/item` | Other assets: the securities that are held and, by kind, the things whose value no statement says (property, a loan, a pension, restricted stock), which are typed here with what says it and the SHA-256 of that document where one is chosen. Each has a page: its value; what records it (statements and trades, or the typed values, each of which can be deleted); and, of a security, every price of it, where a price is typed |
| `/rates` | exchange rates: for each currency in use, the close that prices today and its day, the accounts in it and its closes, each fetched or set by hand; a day's close is set here. The balance sheet says under a line in another currency its amount, the rate and the day of the close |
| `/portfolio` | what net worth is made of, with or without what cannot be had, where each thing opens its entries, their source rows and the files; what each holding has gained where its cost is recorded, where its price is from and whether it is stale, its open and disposed lots, and a newer price is typed here; the page can be read as of an earlier day, and with what is disposed of; the holdings shared out by sector and by country or region; how the investments did, as the money-weighted return (XIRR), the return of this year, the dividend yield, the realized gain and dividend income of the year, and what each figure is from; purchases and sales are typed, each with the broker account and the account that paid where the person says, with the lots that are open and what each sale gained, the cost basis method of a holding that was sold from can be changed, and one whose money is found nowhere is marked to confirm; the dividends, which security paid one and the tax that was withheld from it, and one that no file lists is recorded |
| `/journal` | Journal: what no file lists. The typed entries, newest first; a new one is typed with its lines, and posted or kept as a draft to post or delete later; what a line was for can be left unsaid; it is voided with why; the drafts and the voided ones are listed apart, and a voided one is restored |
| `/accounts` | the accounts by type, each under the one that it is part of, and each opens on its balance and latest transactions; one is added, named, said what it is and put under another, two bank accounts or cards of files are said to be one and taken apart again, an account of a number that keeps several balances shows what each statement called it and why it is filed there, its siblings, and what a person says of a new name or of a balance that a statement leaves out, and one that a person added is deleted; what an asset held or a liability owed before its files is typed |
| `/` | Home: net worth with what it changed by from the day before the period, a line of it at the end of each month of the year up to then, dashed where a month lacks a statement, and net worth by group, a group marked where a balance of it is carried from an earlier month; income, expenses, the change of value and the net profit; the cash by the labels of the top; which months of the year the files cover and what the period lacks, leading to Coverage. A wide screen stands these in columns, two or three, and adds what was spent by category and the latest transactions of the period. With no file yet, the way to the first upload |
| `/balance-sheet` | Balance sheet at the end of a month, a quarter or a year: what is held and owed as a tree of the levels of the accounting standard, money in transit and, under its account, what no record says; a balance carried from an earlier month is marked with it; a line opens its entries, their source rows and the files. Below: what net worth changed by, as profit, change of value, exchange and what was owned before and recorded now; the CSV |
| `/income-statement` | Income statement of the period as a tree that opens in place: income and spending under the levels of the accounting standard and their categories, then the operating profit, the fair value change, the exchange gain, the net profit and the other comprehensive income. The larger amounts stand open, to about ten rows, small ones together as other, what is to confirm and what is unexplained alone; what a person opened stays in the browser, and only a leaf leads on. A total of several months says which; net worth before and after; the CSV |
| `/reports` | the holdings, a score of the quality of the data, and the packages: a tab freezes the reports of the chosen period, says before that whether it would be ready and what is open, shows the whole package before it is frozen, and shows the frozen ones, each with its investment performance, its notes, the annualized income schedule and the sources of every line, downloads them, and prints one or saves it as PDF through the browser. These pages are in another currency where one is chosen |
| `/chat` | a question in plain words about the books, and the answer as it is written, its Markdown shown as headings, lists and tables; the conversations are kept, and can be opened again and deleted. Under an answer: the pages that show what it was made from, how much is open, and a card for each change that the assistant proposes, which is made only when the person confirms it. A question that gets no answer comes back to where it was written. An empty conversation offers questions to start with, about subscriptions and unusual payments among others, and the advisor brief. Until the person has read it, a notice under the question says that what they ask, and what is read of their books to answer, goes to the model provider |
| `/export` | all of the person's data as one ZIP (every table as JSON, the uploaded files and the photos), and the three statements of a period as CSV |
| `/settings` | the base currency of the reports, the accounting standard of the statements, whether prices and rates are fetched by themselves, and the language of the pages |

A payer, a payment, something that is open and the entries behind a figure of a report each have an `Ask`: it opens
the chat with a question about that thing written, to send or to change.

The advisor brief stands in an empty conversation: a card for what keeps a report
package of this year from being ready, for what is open, for prices older than a week, for what is held and for money
without a category, each with the way to its page and to a question about it. The page writes it from the books; no
model does. Whether a package would be ready, and why not, is what `GET /reports/packages/status` says.

The app can be put on the home screen of a phone (`src/app/manifest.ts`) and opens there without the bars of a
browser. A browser that can install it gets the offer on the pages, and an iPhone or iPad how to do it; turned down,
it stays away for a week (`src/lib/install.ts`). It is light or dark as the device is, until the person chooses one by hand; the choice stays in that browser.

**Add**, on every page, opens a panel that takes files, a trade, a typed value or a record of money paid or got
(`src/app/(app)/AddSheet.tsx`); its forms are those of the pages. A record of money says its date or only its month,
the amount, the account, payer and payee, and if wanted a category and labels; before it is saved, the panel says what
becomes of it: a statement line that it is of, a wait for an answer, or counted as typed.

The navigation is Home, Audit, Add, Chat and More: at the side of a wide screen, in a bar that folds to its icons, and
in one row at the bottom of a phone. **More** is two groups, Data (files, rows, other assets, accounts, journal,
portfolio, reports) and Settings (classification, preferences, export). A phone shows them as a page; a wide screen opens the first
of them, and keeps the menu beside each. A wide screen also keeps a tab of each page that was opened above the page,
until it is closed or the person signs out. The bell, at the head of every page, counts what is to do.

A panel that opens over a page is at its side on a phone and in its middle on a wide screen. On a statement page of a
wide screen, what is under a line stands beside the statement instead, which stays in use: the entries behind a figure,
or the transactions of a label of the cash flow. A narrow screen shows the first over the statement and the second
under the line.

On Home and the statement pages the period is chosen by month, quarter or year, stepped through, or picked from a list of the year that says which periods the files cover in full.

The browser speaks to one origin. The web server hands `/api/*` on to the API at `API_URL`
(`http://localhost:8000` when unset). Its headers let a page load from that origin only and let no other page frame it.

| Where | What is there |
|---|---|
| `src/lib/api` | the one layer that speaks to the server: the client, the hooks of the screens, the types |
| `src/components` | what only shows what it is given |
| `src/app` | the pages: each takes data from a hook and hands it to components |

`schema.ts` is written from the OpenAPI schema of the server by `make web-types`. `make web-check` fails when it is
behind the server.

`no-sharp` stands in for the image library of Next.js, whose binaries are LGPL. No page optimises a picture.
