# api

How the outside speaks to the app. A route checks its input, calls one function and shapes the answer.

| Route | What it does |
|---|---|
| `POST /auth/register` | create the account (`email`, `password`, `display_name`) via `infra2_sdk.auth` |
| `POST /auth/login` | sign in with form `username`/`password` and set an HttpOnly cookie (`204`) |
| `POST /auth/logout` | end the session of this cookie (`204`) |
| `POST /auth/bearer/login`, `POST /auth/bearer/logout` | issue or revoke a Redis-backed bearer token |
| `POST /auth/logout-all`, `GET /auth/me`, `PATCH /auth/me`, `POST /auth/me/password`, `DELETE /auth/me`, `/auth/api-keys` | SDK account management routes |
| `GET /settings`, `PATCH /settings` | base currency, the accounting standard (`HK`, `US`), whether the model judges payers, token budget of the look at pictures, and `fetch_prices`: whether prices and exchange rates are asked of the market without being told |
| `POST /files` | upload one file (multipart field `file`); it is queued for reading. The bytes of a deleted file bring that file back, with its id and what was said of it, and a file that was read is not read again. Fields `account_id` (of an account of files, or one that the person made of what is had or owed), `currency`, `institution` and `note` may say what it is of |
| `GET /files` | the user's files, newest first, with stage, reason, upload time, how many `rows` each lists, whether they are in the books and what a person is asked about each, `asks` (`limit`, `offset`) |
| `GET /files/{id}`, `GET /files/{id}/content` | one file, and its bytes |
| `GET /files/{id}/readings` | each attempt to read the file, the newest first: when, why it failed, what went with it, and what it found (rows, accounts, whether they add up) |
| `GET /files/{id}/pages`, `GET /files/{id}/pages/{page}` | how many pages can be looked at (`shown`, `count`; a CSV export has none), and one of them as a picture |
| `PATCH /files/{id}` | answer what a file does not say (`account_id`, `currency`, `institution`): nothing is read again, and the books follow before the answer is back (`204`) |
| `POST /files/{id}/reading` | read the file again, after a failure or because it was read wrongly (`202`). What helps to read it can go with it: `note`, `keywords` that it prints (20 of 64 characters) and `pages` to look at closely (25 of 1-500) |
| `POST /files/{id}/password` | the password of a locked PDF (`locked`); it is then read (`202`, a wrong one `422`) |
| `DELETE /files/{id}` | take the file away; what it brought leaves the books and the reports. It is kept, listed by `GET /files?deleted=true`. `purge=true` deletes it for good, its original included, deleted before or not |
| `POST /files/{id}/restore` | take a deleted file back into the books (`204`) |
| `GET /source-rows` | the lines read from the user's files, file by file (`limit`, `offset`); with `file_id`, those of one file; `picture`: what a picture in the file says of the row; `transaction`: false for a line that is kept and is no movement (a total, a balance) |
| `GET /file-headers` | for each account of each file read: last four of its number, institution, card or not, the first and last day that the file shows of it, printed balances, whether its rows add up to them, the holdings it lists, what of that list does not add up and its account of the books (of a receipt that a statement lists, the account that paid); with `file_id`, those of one file |
| `GET /accounts` | the accounts of the books with their files and their balances as the reports have them, of one day when `as_of` is given; `made`: a person made it; `parent_id`: what it is part of; `code`, `description`, `active`: `false` after a person deactivated it; `kind_guessed`: only the model has said its kind; `holder_id`: the same for the balances of one account number; `statements`: what each called the balance and why it is filed there; `left_out`: a later statement of the number does not list it |
| `GET /accounts/coverage` | for each account that files are of: the months that are held and missing, the days that no file covers and those that two do, how old the latest one is on `as_of_date` (today) and the balance that it ends with, its `institution` and the last four of its number (`number_ending`) |
| `POST /accounts` | make an account: `name`, `type`, `currency`, and if wanted `kind` (it has to fit the type), `parent_id`, `code` and `description` |
| `PATCH /accounts/{id}` | rename any account, give it a `code` or `description`, say what kind it is, put it under another, or deactivate it (`active`); `null` takes back what was said |
| `POST /accounts/kind-suggestions` | ask the model what kind the accounts are that nobody knows the kind of (`asked`, `suggested`); its answers hold until a person says otherwise. `503` without a model |
| `POST /accounts/{id}/merge`, `POST /accounts/{id}/unmerge` | two bank accounts or cards that are one: `into_id` stays; `unmerge` takes the other out again (`204`) |
| `POST /accounts/{id}/omitted` | of a balance that a later statement leaves out: `answer` `still` or `closed`; `null` takes it back. `422` where the total of the statement says it (`204`) |
| `POST /accounts/{id}/filing` | of a `name` that statements give a balance: `answer` `same` or `apart`; `null` takes it back (`204`) |
| `PUT /accounts/opening-balances` | what accounts held, or what was owed on them, at the start of `day` (`balances`: amount by account id; `memo` if wanted); each is a typed entry that replaces the one typed before for its account. All are kept, or none (`204`) |
| `DELETE /accounts/{id}` | delete an account that a person made and that nothing is on (`409` else); what is part of it moves up |
| `GET /journal-entries` | the entries, day by day, with their lines (`limit`, `offset`); `typed` marks those that a person typed, `files` names those that each is from, `typed=true` lists only those and `account_id` only those of one account; `newest_first=true` turns the order round. `status=void`: the voided ones, newest first; `status=draft`: those that wait to be posted |
| `POST /journal-entries` | type an entry: `day`, `memo`, at least two `lines` of `account_id`, `direction`, `amount`, for another currency `rate`; debits that differ from the credits are `422`. A line without `account_id` is to confirm: nobody has said what the money was for. `draft`: keep it, and book it only once it is posted |
| `POST /journal-entries/preview` | what would happen if a note of `day`, `lines` and `month_only` were kept: it is a `line` of a file, it `waits` (`why`), or it is `counted` as typed (`why` `fills`: it is exactly what a gap lacked), with the line that it is or looks like. Nothing is written |
| `POST /journal-entries/{id}/post` | take a draft into the books (`204`) |
| `DELETE /journal-entries/{id}` | delete a draft (`204`); what is in the books is voided, not deleted (`404`) |
| `POST /journal-entries/{id}/void` | take a typed entry out of the books, with the `reason` (`204`); what files say is not voided (`404`) |
| `POST /journal-entries/{id}/restore` | take a voided entry into the books again (`204`) |
| `GET /resolutions` | for each row in the books: its own account, its event, the other side of a transfer and the transaction that it is booked in (`limit`, `offset`) |
| `GET /transactions` | the movements of money of the days `start` to `end`, each once, the latest first: lines, what it did to own accounts (`moved`, `paid_from`, `paid_to`, `transfer`), who decided what it is (`how`), whether it was looked at (`reviewed`), changed (`changed`) or wants a decision (`needs_look`: to confirm, waiting, a match that the model made, or changed since it was looked at; the model's word on a category alone is no reason); the labels of each group (`tags`, with who filed it); why one is not counted (`waiting`) and what it says moved (`noted`); whether two statements, or a statement and a note, record one movement of it, which counts once (`listed_twice`); `total` and `to_look` count the days asked for and left by `status` (`to_look`, `changed`, `listed_twice`, `paired`: of two rows, or a transfer) and by labels (`tag_id`, once for each: in each group asked about, one of them or one under it) (`limit`, `offset`) |
| `GET /tags`, `POST /tags` | the labels, a parent before its children, with how many transactions each files, whether a group takes `several` and whether the model is being asked; whether it is `judging` and what it `judged` (`id`, `tag_id`, `moved`); make a label (`name`, `parent_id`; without one, a new group) |
| `PATCH /tags/{id}`, `DELETE /tags/{id}` | rename a label (`name`) or set whether a group takes several labels (`several`); take a label of the person's own away with what is under it |
| `POST /tags/judged/{id}/undo` | put back the labels that the model moved then, but those said since (`204`) |
| `GET /transactions/{id}` | one transaction: its lines with their days, where the model's word decides what it is, why it said so (`model_reason`), the `evidence` that it rests on (rows, or the `cash` of a withdrawal), what a person did on it (`changes`), its `history` and, when the books have it no more, the one that took its rows (`successor_id`). Of a payment of a card, `settles` says what it paid; of a purchase, `settled_by` says when it was paid |
| `POST /transactions/{id}/words` | say one thing of it, by `aspect`: `merge` (`other_id`, whose rows join it), `remark` (`kind`, `text`, `amount`; the amount of a `receipt` is what moved where no statement line and no correction says it, else it counts nowhere), `account` (`account_id`: of a note or a thing that waits, the account that the money is of), `category` (with `account` or `for_payer`), `split` (`shares`), `cash` (`account_id`: the cash account that the money of a withdrawal went to), `void` (`restore` takes it back; of a transaction of notes, the notes), `alone` (of a note, it takes off its line or the withdrawal that its cash is of; of a transaction with a receipt, the receipt), `pair` (`row_id`, `same`: whether a note is that line, or whether that row of another file is the same payment as the rows of this transaction), `amount`, `day`, `reviewed` or `tag` (`group_id` and `tag_ids`, none for no label, more than one only of a group that takes several; `posting`, of one line of a split, as the line names it; `reset` takes it back); `row_id` when it is of one row (`204`) |
| `GET /transactions/{id}/exchange` | of an exchange of currencies: what was `sold` and `bought`, the `deal_rate` and the `day_rate` (one `rate_of` in `rate_in`) with its `rate_day`, and the `difference` in the base currency; `404` for anything else |
| `GET /transactions/{id}/refunds`, `PUT /transactions/{id}/refunds` | the purchase that a refund gives back (`refund_of`) and what gave a purchase back (`refunded_by`), as a person linked them; `PUT` with `purchase_id` links and books the refund under the category of the purchase, `null` takes it back |
| `GET /records` | everything that was put in: files, notes, things added, trades, and the values, prices and rates that were stated; each with its `status` and `state`; `order` `period` or `added`, `state` `working`, `to_do`, `done` |
| `POST /transactions/{id}/photos`, `GET /transactions/{id}/photos/{photo_id}` | keep a PNG or JPEG picture with it (multipart `file`, `text`, `row_id`; `204`), and give it back. It counts no money; `remarks` of the transaction names it |
| `POST /transactions/{id}/undo` | take back one of its `changes`, by `act`: what held before it holds again (`204`). Where later changes would lose what they were done on, `409` names them and `with_later` takes them along |
| `GET /book-rows` | for each row that is in the books, of the file `file_id` or of all files: its category, a named account, the account that it is of, the other side of a transfer, who is on the other side, whether a person said it, the transaction that it is in, and its `state`: `counted`, `duplicate`, `evidence`, `struck` or `read_wrong` |
| `GET /categories` | the categories that a person can choose, and the accounts that they have named under each, and the category tree (`nodes`) of their accounting standard with their own nodes: income, expense, assets and liabilities |
| `POST /category-nodes`, `DELETE /category-nodes/{id}` | make a node of one's own under one of the tree (`parent`, `name`), and remove it with what is under it; its postings stay in the category |
| `GET /payers` | every payer of what is in the books, with its category, who said it, and its movements, most money first |
| `POST /payers/judging` | have the model judge every payer that no person said, once more (`202`) |
| `GET /payers/judging` | whether it runs, and how many payers the last one judged |
| `GET /payee-rules`, `DELETE /payee-rules/{id}` | what a person said every movement of a payee is (`payee`, `money_in`, `category`, `account`), the latest first; undo one (`204`) |
| `GET /to-confirm` | the one list of what is open: files that could not be read, what a file does not say of its currency or account, then money that no row explains, payers that nobody knows and notes and receipts that are not counted (`note`, with the line that each may be in `movements`, its `transaction_id`, and `receipt` where it is one), most money first, then accounts of unknown kind and securities without a value. Before the money: a balance that a statement leaves out (`omitted`) and one that was filed by its figures under a new name (`filing`, with `balance_name`) |
| `PUT /judgements` | a list of a person's words: a category for the movement of a row, or for its payer, and if wanted an account of their own under it; `null` takes it back. All are kept, or none, and the books are worked out once |
| `GET /to-confirm/done` | what was answered about balances (`omitted`, `filing`), to take back |
| `GET /exchange-rates` | each currency in use: the close that prices today, its closes and who set them, and the accounts and things in it |
| `PUT /exchange-rates` | set the close of a currency of a day, in the base currency; it counts before a fetched one of the day |
| `DELETE /exchange-rates` | take the close that a person set of `currency` and `day` back: the fetched one, if any, counts again (`204`) |
| `GET /prices` | every price of the security `symbol` that was stated or fetched, the newest day first |
| `PUT /prices` | the price of a unit of a security, named by its symbol or else its name, on a day |
| `GET /valuations` | the values that the person typed, the newest day first, and the kinds that one can be typed of |
| `PUT /valuations` | what a thing is worth on a day, and the evidence of it: `source` (what says it, and where) and the `evidence_sha256` of that document; the same thing and day typed again is corrected |
| `DELETE /valuations/{id}` | take a typed value back |
| `GET /dividends` | the dividends of the books, the newest first: what arrived, the tax that was said to be withheld, the gross |
| `PUT /dividends` | the tax that was withheld from a dividend, named by the day, currency and amount of the payment |
| `POST /dividends` | record a dividend, also one that no file lists: `day`, `currency`, `gross`, `tax` withheld, `security`, and `account_id` that received it (none: `Brokerage Cash`); recorded again it is the same one (`204`) |
| `DELETE /dividends/{id}` | take that back, and with it the money of a dividend that was recorded |
| `GET /trades` | the trades that the person typed, the newest day first, with the cost and gain of each sale, whether one is `to_reconcile`, and its payment or what may be it; and up to `as_of_date` (all) the open lots and what each sale took |
| `POST /trades` | a purchase or a sale in units (`price` may be left out: that of the day before), which units a sale takes, and, where said, the broker account and the account that the money moved on |
| `POST /trades/{id}/payment` | say whether the movement `entry_id` is the payment of the trade (`same`) (`204`) |
| `PUT /trades/method` | which units the sales of the security `symbol` take, said afterwards: its lots and gains are worked out again (`204`) |
| `DELETE /trades/{id}` | take a typed trade back, with the money that it moved |
| `PUT /trades/{id}` | say a typed trade anew, under its id; one that was had already stays so unless an account that paid it is said (`204`) |
| `POST /assets` | add a thing that a person has, from a `day` on: `kind`, `name`, `currency`, `quantity`, the `price` of one (none for money lent or deposited, where `quantity` is the amount), `paid_from` an own account or nothing, `let` of a property, `custom_kind_id` of a kind of one's own. The line that paid is found by itself, and not taken where it is filed as something else unless `link_transaction_id` names it; `separate_payment`: no line that is there is this payment. `waits`: the statement of that day does not list the payment, so nothing counts until the person answers |
| `POST /assets/preview` | of the same body, what would happen to the payment (`outcome`, and the `line` of a statement); nothing is written |
| `GET /assets` | each thing that is held or owed beside the money, once, with what it is worth on `as_of_date` (today); `total` is of what is held |
| `GET /assets/item` | one of them by `symbol`, or by `kind` and `name`: what it was worth over time (`series`), its `records`, the `prices` of a security and the `accounts` that hold it |
| `POST /assets/{account_id}/records` | more of a thing (`side` `BUY`) or less (`SELL`): gold bought, a car sold, a deposit taken out, money lent paid back; `quantity` (of money, the amount), the `price` of one, `cash_account_id` or none, which stands as to be reconciled; `link_transaction_id` and `separate_payment` as above. `POST /journal-entries/{id}/void` takes a record away |
| `GET`, `POST /asset-kinds`, `DELETE /asset-kinds/{id}` | kinds of things of one's own: `name`, `unit`, `price_source`; one that a thing is of is not removed (`409`) |
| `PUT /assets/use` | say whether a property is let or lived in: what its value changes by is profit, or other comprehensive income (`204`) |
| `GET /reports/periods` | of each month and quarter of `year`, and of the whole of it: `full`, `part` or `none` of the accounts that are expected hold it; an account is expected until the month in which it was closed or came to zero |
| `GET /reports/currencies` | the currencies that a report can be read in: the base currency and each with a rate |
| `GET /reports/quality` | how good the books of `as_of_date` (today) are: a score of 100, a grade, and what each part of it lacks |
| `GET /reports/balance-sheet` | at the end of `as_of_date` (today). `currency` reads it, and the income statement, the cash flow, the holdings, the overview, the exports and a new package, in another currency than the base one. `include_restricted=false`, here and on the overview, net worth and the sheet's CSV, leaves out what cannot be had and what is owed on it, and `excluded_holdings` names it by class. Each line stands on a level of the assets or liabilities of the category tree (`node`, `nodes`) |
| `GET /reports/balance-sheet/causes` | the entries that keep the sheet of `as_of_date` from adding up, each with its part of the difference, rows and files; none for a sheet that adds up |
| `GET /reports/income-statement` | from `start_date` (1 January) to `end_date` (today). `account_type` (`income`, `expense`) keeps one side and `tags`, once for each, the lines of those categories; so does its CSV. What statements do not add up to is in no profit (`statement_difference`), and `realized_gain` is the income of sales, on its own node `REALIZED_GAIN` |
| `GET /reports/cash-flow` | the same period, by the labels of one group (`group_id`, of a group that takes one label): `lines`, and their sums `by_label` up the tree of labels; what a statement does not add up to is apart from what no record says |
| `GET /reports/cash-flow/bridge` | from the operating profit of `start_date` to `end_date` to the net cash flow of the statement: the `steps` between them, which add up (`realized_gain`: taken out of the profit and put with the money received, `card_debt`, `fund_trades`, `loan_principal`, `asset_purchases`, `non_cash_value`, `in_transit`: own accounts without statements, `unexplained_not_in_bank`, `statement_difference`, `rates`), and the money that no label of the group takes (`buckets`); `group_id` and `view` as above |
| `GET /reports/net-worth` | total assets, total liabilities and net assets over `start_date` (1 January) to `end_date` (today): for each day, or for each month of a period longer than 92 days |
| `GET /reports/performance` | how the investments did from `start_date` (1 January) to `end_date` (today): the money-weighted return (`xirr`), the return of the period, the dividend yield, the realized gain and dividend income of the year, what each figure is from, and why one is not there |
| `GET /reports/allocation` | net worth of `as_of_date` (today) by class, liquidity and currency; `include_restricted=false` leaves out what cannot be had and what is owed on it |
| `GET /reports/holdings` | what is held at the end of `as_of_date` (today); `include_disposed=true` lists what was held before and is not |
| `GET /reports/overview` | the three of the same period, what net assets changed by in it, and the savings rate |
| `GET /reports/position` | at the end of `as_of_date`: property, investments, cash, debts, other and money in transit (the levels of the balance sheet, with homes and money in transit told apart), what each moved by since `compare_to`, and the oldest balance that is carried into it; they come to the net assets of the balance sheet |
| `GET /reports/account` | how a line of the balance sheet (`account_id`, or the `holder_id` of a number) comes to its total from `start_date` to `end_date`: what was there before, each movement, what is unexplained of days that no file covers and of a statement that does not add up, and what values and rates changed |
| `GET /reports/gaps` | the months that no statement holds, a card for each stretch of an account number, with the balances around it and what of it no record says; the amounts add up to the unexplained of days that no file covers |
| `GET /reports/income-statement/category` | every entry of one `category` of the period, of all accounts and currencies; `UNEXPLAINED` and `UNEXPLAINED_ON_STATEMENTS` list what no record says by account |
| `GET /reports/income-statement/exchange` | what the exchange gain is made of: each balance of money or debt in another currency, each typed one and each exchange of currencies |
| `GET /reports/tag` | one label (`tag_id`) with what is under it, over `start_date` to `end_date`: the cash that moved (`paid`), what is dated in the period (`incurred`), what a card still owes (`owed`) and its `children` |
| `GET /reports/{balance-sheet,income-statement,cash-flow}/export` | that report of the same days as CSV |
| `GET /export` | all that is stored of the user as a ZIP: the settings, the rows of each table as JSON, the uploaded files and the photos. Passwords, keys and tokens are not in it |
| `GET /reports/coverage` | the first day of the books up to `as_of_date` (today) |
| `POST /reports/packages` | freeze the reports from `start_date` (1 January) to `end_date` (today) as a package (`201`); what is restricted or illiquid, and what is owed on it, is left off its balance sheet and named in its notes, unless `include_restricted` is true |
| `GET /reports/packages/preview` | the document of a package of the same days, as it would be frozen now; nothing is kept |
| `GET /reports/packages/status` | the `readiness` and `open_points` of a package of the same days, if it were frozen now |
| `GET /reports/packages`, `GET /reports/packages/{id}` | the packages, newest first (`limit`, `offset`), and one with its document as it was made |
| `GET /reports/packages/{id}/export` | that package as `format=csv`, `json` or `zip` |
| `GET /reports/holdings/entries` | what one line of the holdings is from: `account_id`, `currency` and `security` (its symbol, or its name); the lists that hold it |
| `GET /reports/balance-sheet/entries` | the entries of the line `account_id` in `currency`, with their source rows and files |
| `GET /reports/income-statement/entries` | the same, of a line of the period |
| `GET /reports/cash-flow/entries` | the same, of the line `line_id` of the period; `stated` is the difference to the stated balances (`cash_bridge.opening_stock_adjustment`); `line_id` may also be `unexplained` or `statement_difference` |
| `POST /chat` | a question about the books (`message`, and `session_id` of the conversation that it goes on); the reply comes as server-sent events: `delta` with a piece of its `text`, then `done` with the `session_id`, or `error` with a `detail`, and then nothing is kept |
| `GET /chat/sessions`, `GET /chat/sessions/{id}`, `DELETE /chat/sessions/{id}` | the conversations, the one with the newest message first (`limit`, `offset`), the messages of one, and its end. An answer has `links` (`label`, `href`) to the pages that show what it was made from, and `proposals` of changes; `POST /chat/messages/{id}/proposals/{n}` keeps whether the person confirmed one or left it |

## Screens of the redesign

| Screen | Route | Status |
|---|---|---|
| period picker | `GET /reports/periods` | served |
| bell and to-do cards | `GET /to-confirm` | served |
| missing statements | `GET /accounts/coverage` (`institution`, `number_ending`) | served |
| missing statements, with amounts | `GET /reports/gaps` | served |
| home and balance sheet groups | `GET /reports/position` | served |
| home, statements | `GET /reports/overview`, `net-worth`, `balance-sheet`, `income-statement`, `cash-flow` | served |
| how an account comes to its total | `GET /reports/account` (replaces `balance-sheet/entries` for accounts) | served |
| one category | `GET /reports/income-statement/category` | served |
| exchange gain | `GET /reports/income-statement/exchange` | served |
| profit to cash | `GET /reports/cash-flow/bridge` | served |
| one label | `GET /reports/tag` | served |
| audit list and its filters | `GET /transactions` (`status`, `tag_id`) | served |
| transaction and its menu | `GET /transactions/{id}`, `words`, `photos`, `undo` | served |
| exchange card of a transaction | `GET /transactions/{id}/exchange` | served |
| add a note, upload | `POST /journal-entries`, `preview`, `POST /files` | served |
| add an asset | `POST /assets` | served |
| kinds of assets of one's own (`custom_kind_id` of `POST /assets`) | `GET`, `POST`, `DELETE /asset-kinds` | served |
| naming the line that paid (`link_transaction_id`), or that none did (`separate_payment`) | `POST /assets` | served |
| take out, pay back, buy or sell a thing | `POST /assets/{account_id}/records` | served |
| an asset whose payment waits for its statement (`waits`) | `POST /assets` | served |
| to-do items already done | `GET /to-confirm/done`, `GET /payee-rules` | served |
| all lines, with base amounts | `GET /book-rows` | served |
| group sums, settlement badges, category filter | `GET /transactions` (`group_by`, `node`, `settles`) | served |
| before and after of each change | `GET /transactions/{id}` (`changes[].before`, `history[].lines`) | served |
| refund and its purchase | `GET`, `PUT /transactions/{id}/refunds` | served |
| payment preview of an asset | `POST /assets/preview` | served |
| assets and one asset | `GET /assets`, `GET /assets/item` | served |
| let or lived in | `PUT /assets/use` | served |
| change a trade | `PUT /trades/{id}` | served |
| exchange rates | `GET`, `PUT /exchange-rates` | served |
| remove a typed rate | `DELETE /exchange-rates` | served |
| documents and records | `GET /files`, `GET /file-headers` | served |
| files and typed records in one list | `GET /records` | served |
| chat, classification, preferences, export | `/chat`, `/payers`, `/tags`, `/categories`, `/settings`, `/export` | served |

A report of a period that starts after it ends is `422`.

An upload that cannot be queued answers `503` and records nothing; a second reading that cannot be queued leaves the
file as it was.

A request body holds at most a 10 MB file and 64 KiB around it: a larger one is `413`, before the login is looked
at and also when it comes without a `Content-Length`. A body that declares itself too large is answered by the framework
in plain text, not with the error body of the app.

Every route but register, login and logout needs a login: `Authorization: Bearer <token>` or the cookie. A write by
cookie from a page of another host is `403`. Too many logins or registrations are `429`. Another
user's id is `404`. Every error has the body `{error_id, detail, request_id}`, and an input error does not repeat
what was sent. `/health` and `/api/health` come from the SDK.
