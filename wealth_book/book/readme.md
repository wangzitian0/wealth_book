# book

Which own account a file is of, which rows are one event, which two events are one transfer, what each payer is, and
the entry of each event. It all follows from all rows of all files and from what a person typed, and is worked out
again after each file that is read, each new exchange rate, each word of a person and each entry that they type or
void. So the order of upload does not matter. The rates that the
rows lack are asked for first (`pricing`), and again before a report: a rate that arrives then books them anew.

## Own accounts

- A file that prints the number of its account says which it is. For the others the history says it: the file goes on
  with an account that it continues or shares rows with, and is another one where it shows other rows on the same days.
- Where the history says nothing and one account could take the file, it goes there, to confirm. Where the file or that
  account names no bank, it does not if both print balances of days apart: it would replace that account's balance, so
  it stays an account of its own, and is asked about.
- Files of one number are of one account when their institutions have the same name, apart from punctuation and the
  legal form, or when one file goes on where the other ends.
- An account that no file names - no number and no institution - is to confirm.
- A file that only lists what is held is of an own account too, one of investments. `holders` says which account
  each list is of. No file with money and without a number goes to an account of which the files only list what is
  held: it stays an account of its own.
- A transfer or an investment whose text names the institution of such an account, as a broker whose files show no
  money, went to it or came from it. Not when an account with money has the same institution, and not when a person
  named an account of their own for it.
- A receipt names no account. Until a person says which account paid it, or that it was cash, as for any file, it
  waits in the list of what is open and is counted nowhere; `Receipts` of its currency holds it meanwhile. No statement
  of another account takes it, as that account would no longer end at the balance that its statement prints.

## Balances of one number

A number may keep several balances apart under names of their own, as a time deposit beside the demand money: each is
an own account of one holder, and is named after its number and its name. The name that a statement writes says which
one it shows (`accounts._by_name`). A new name that opens where a balance closed, which the same file does not list, is
filed there; one that opens with money that no balance closed with is a new account. Both are asked about (`filing`),
and are not `confirmed` until a person says "same" or "apart" (`answer_filing`).

A later statement of the number that does not list a balance (`omitted.py`; an export of one balance says nothing of
the others) is judged by the total that it prints over the number, where the total and all balances are of one currency.
Else the last balance is carried, and a person is asked once (`answer_omitted`): still there, or closed. Closed, the
balance is nothing from the end of that statement. Money of exactly its amount that came in on another own account
meanwhile is a transfer from it; where there is none, it is unexplained. It stays closed for those days when the name is
listed again later, which by itself asks nothing. Both answers are words and can be taken back.
No row of a file changes.

## Balances of a file

Of a file that lists holdings, the printed balances of a currency are money only when both are printed, the rows lead
from the opening one to the closing one, and the closing one is not the total of the holdings. Else they are not used.

The opening and closing balance that a file prints are used as printed. A file that prints the balance beside its rows
only, as many bank exports do, gives the missing one by working back from those, when at least half of the steps from
one printed balance to the next add up. Else, where a file prints one balance alone, the other is what its rows lead
from or to, so the account ends at the printed closing balance, or goes on from the opening one.

## What the files cover

For each account that files are of, `coverage` says from the days that each file shows of it: the months of which a
file holds a day, and those of which none does between the first and the last; the days that no file covers, unless one
file ends with the balance that the next opens with, as no money moved in them; the days that two files both show,
which count once; the last day shown, whether it is more than 45 days old, and the balance that it ends with. A statement may open on the day that the
one before it ends: that is no overlap. A list of holdings of one day covers no stretch, and a receipt covers nothing.

A file without a number that could go on with several accounts is not counted on top of them: until a person says, it
is in the one whose balance it goes on from.

A file is asked about its account where the books put it somewhere for want of better: several accounts could be it,
or the file names no number and no bank and there is no history to show which account it goes on with. It is asked
about the currency where neither it nor a person names one. Both are asked once the file is in the books, the account
once every file is. A person's answer names one of their accounts, the one it is in or another, or its bank; a
receipt is not asked about its account.

## Events and transfers

- Rows of two files with the same account, currency, day, direction and amount are one event. Two in one file are two.
  So are rows at most 3 days apart that bear one reference number: a number of 8 digits or more that only the rows of
  one movement bear, at most one of a file. A number that rows further apart or of other amounts bear is of a shop or an
  account, and joins nothing; nor do two files whose printed balances are of days apart.
- Rows of two files of one account that are at most 3 days and 5% apart may be one payment too: booked later by one
  file, or with a fee. No rule joins them: the model judges the pair. Where it is sure, they are one event, marked as
  judged; else both count and the pair is on the list of what is open (`same`), until a person says one payment or two.
  A file never has two of its own rows joined this way. The answer is kept under what the two rows say, so it holds in
  any order of upload and is not asked again; taking the change back asks it again.
- A record beside the statements, as a receipt, stands for a listed movement of its currency, direction and amount,
  of its account where it names one, at most 3 days away, as a card books late. The nearest day first, and one record
  for one movement at most, which counts once. A record that stands for none is a movement of its own, so a second
  receipt of one day and amount is a second payment.
- A transfer joins what left one own account with what reached another, 3 days before to 7 days after. One side says
  that it is one, or neither says anything else. Across currencies the two values differ by at most 3%. The two sides
  are one transaction, and each goes through the money in transit on its own day, in the currency that it left in.
- In one currency, a side that says it is a transfer also joins one where up to 3% less arrived, if neither names anyone
  else: the difference is a fee, a posting of its own.
- A side that is not read yet waits in transit for up to 45 days. Else the other side is an own account outside these
  books: neither income nor spending. The bill of a card whose statements were not uploaded is spending, until they
  are: then the card's own rows are in its place.

## Payers

The model judges each payer once, with all payers in front of it, when no file of the user still waits to be read. It
is asked three times and the majority counts. A call that fails leaves the payers to confirm, and an answer that numbers
the payers from 1 counts as none. Money back from a
seller - a refund or a reversal - takes the category of the purchase and lowers that spending. Where the owner spent
less on that category, in that currency, than came back, it is income, `Refunds`; other income needs money in. A person's word, on one
row or on its payer, wins and can be taken back: what was said before it, by the model or on the payer, holds again. A word on one row is kept under what the movement says (day,
direction, amount, currency, payer), so it holds when the file is read or uploaded again.

The setting `ai_classification` turns this off: no payer is asked about, no picture is looked at and no kind of account
is suggested, so every new payer is to confirm until the person says what it is. What was judged before stays.

## Pictures

After the books have the files of an upload, the pictures in them are looked at (`extraction`), the PDF with the
largest movement that is to confirm first. What a picture names is the payer of its row from then on: it is judged, and
the books follow. A person's word wins, on the pictured payer and else on the printed one; then the model's word on the
pictured payer, then on the printed one, and a picture that the model cannot judge takes no category away.

The setting `look_budget_tokens` (150,000) bounds the tokens of a look and of judging what it names, for the files of
one upload; it starts again with the next file that is read, and 0 turns the looking off. A reading is looked at once,
and a file that is read again is looked at again. A look that fails changes nothing.

A person's word on a payer is their rule for the payee: it labels the payments of later statements too. The rules are
listed (`payee_rules`), and one can be undone (`forget_rule`): what was said before it holds again. A word on one
transaction wins over the rule. A word for the whole payer, said on one transaction, takes back the words on that row.

## Judging again

A payer is judged once. A person can have the model judge every payer that they did not say themselves once more,
for example with a better model or after a file was read again with a hint. It runs as a job; a payer that the model
gives no answer for stays as it was. The labels of the person's own are judged again after it.

`GET /book-rows` says of each row of a file, or of all files: its category, the account that it is of, who is on the
other side, and whether it counts. It does not count where another file lists the same money (`duplicate`), where it is
a receipt of a line of a statement (`evidence`) or where a person struck it out (`struck`). The Rows page groups the
rows of all files by category, account, counterparty, file or this state.

## What a person says of a transaction

A person can say what a transaction is, split it over several categories, strike out a row that is not real, correct an
amount or a day that was read wrong, keep rows apart that are no one movement, and mark it as looked at. Each is kept as
a word on the movements of its rows, so it holds when a file is read or uploaded again. What a split leaves of the money
is to confirm. A struck-out row is in no report and stays with its transaction. An amount or a day is put right on every
row of one side, so that they stay one movement; the balances that a file prints stay what they are. Of a note that no
line stands for, the amount and the day are put right on the note, where it has one amount. A movement is
known by what it was first read as, so what was said of it holds when a file read again shows another day, amount or
payer: the old and the new rows are aligned by day, amount and balance, the rest by their place in the file.

The money of a withdrawal can be said to have gone to a cash account of the person (`to_cash`): it is a transfer then,
and what notes say that account paid is spent from it.

A transaction of notes alone takes the same words: its category or a split is kept with the note and rewrites what
the note says the money was for, so it holds when a statement arrives for the note or leaves. It can be merged, taken
apart again, given evidence, and struck out, which voids the note.

A person can also put one transaction into another (`merge`): its rows join the other's, which keeps its id, and
each row keeps the category and labels that were its own. Taking a row out (`alone`) gives it back the id that it had.
They can add what a receipt said, a remark or a photo to a line or a note (`add_remark`, `add_photo`): it is shown with
the transaction and counts no money, but for a typed receipt with an amount where no statement line and no correction
says it: the note, or the picture of a receipt, then moved what the receipt says, and taking the receipt back takes that
back.

A person can say which purchase a refund gives back (`link_refund`). The refund stays a transaction of its own day; it
is booked under the category of the purchase, and the link and the category are taken back together. `refunds` reads the
link from either end, `exchange` the two sides and rates of an exchange of currencies, and `typed_records` what a person
typed with where each record stands.

Words are added and never changed: what was said, when and by whom is kept, and taking one back is one more word that
brings back what held before. Where later steps were done on what the step taken back made, as a split of a
transaction that a merge put together, taking it back asks first (`Conflict`) and takes them along. A look holds for the state of the transaction that was seen: one that changes afterwards,
or gets a remark, a photo or a label, wants a look again.

## Labels

A person keeps a tree of labels whose tops are groups. A transaction has at most one label of a group, unless the group
is set to take several (`several`): the labels of such a group overlap, so they only filter and cannot head the cash
flow statement. The group of the use of money is there from the start, always takes one label, and its labels take the
books' categories, so a transaction has a label as soon as its category is known; a second group is empty, for labels
of the person's own. Of a split, each posting of a category can have labels of its own (`postings` names them); one
without has those of the transaction. A person's label holds when its files are read again. What a person said wins
over the model, and the model over the category. A label that the product brings can be renamed, not removed.

The model answers once for each payer, and the answer is kept as a word, with the categories that it saw: a rebuild
asks nothing. A job asks it about a new label, about payers that a file read later brings, and about a payer whose
category a person changed. After a new label or a changed category, the job counts the transactions whose labels are
now others (`judged`), and `undo_judged` puts back what the model had said before. A person's labels are never changed,
and a call that fails or a model that is switched off changes nothing.

## Accounts that a person names

A person adds nodes of their own to the category tree, under an upper level, a category or another node of theirs
(`category_tree.py`). A posting is put on one by naming it as the account of its category, and counts into every node
above it. Removing a node removes no posting: it counts into its category again.

A word can name an account under its category: an income, a spending, a loan or an investment. The account is there as
long as a word names it, is of the type of the category, and takes what its word is about. Loan principal that names a
debt that the person made (`GET /categories` lists these under it) goes to that account itself: its opening balance and
a noted total then have the repayment, once.

## What a person types

An entry that a person types is a record of its own and one more source of the books: no row is changed by it. Its
debits equal its credits; a rate that the person types is kept with it, and one that is left out is that of the close
of its day, also one that is fetched or corrected later. What other rates later leave open of it is an exchange
difference. It can say who is on the other side (`counterparty`), which is kept as a word on the note. A
transaction gives that name, else the payer of its rows, and none for a move between own accounts. It can be voided,
with why: it then is in no report, still listed as voided, and can be restored.
What files say is not voided. A line whose account is left out is to confirm. It can also be kept as a draft, which is in no report until it is posted, and can be deleted until then.

A thing that a person has (`POST /assets`: a property, a car, gold, a wealth product, money lent or something else) is
such an entry, at its quantity times the price of one, on an account of its name that is made where there is none. The
other side is the own account that paid, of its currency - that movement is the purchase and no spending - or, where
nothing was paid, the opening balances. A stock or a fund is a trade (`portfolio`). A typed value of the same thing
(`PUT /valuations`) is a thing of its own and counts beside it.

## A statement says how much, a note says what for

An entry that a person typed (a note) and a receipt are evidence of money, and a line of a statement decides how much
of it moved, and on which day. A row of a file that moves the same amount the same way on the same account, at most 3
days from a typed line, is that line: the entry stands for the row, takes its day, and keeps what the person said it was
for; the money is counted once and the row is no question of its payer. Each line stands for one row, the closest first.
Without the entry the row is booked again. An opening balance is no movement and stands for none.

A row may be read wrong, and a person who typed what moved is trusted over it. Where the rows of a file do not reach
its printed closing balance, a typed line of the same account and currency, at most 3 days from a row of that file, that
differs from the row by exactly what is left open stands for it: the money is counted once, as typed, and the file no
longer falls short. The resolution of the row says why. The row stays as it was read.

A statement that prints both its balances lists all the money of its account on its days. So a note or a receipt that no
line of it stands for is not counted: it is kept, in no report, and waits in the list of what is open. Where the rows
leave the two balances apart, or one statement does not begin where the last one ended, a note that exactly fills the gap
is counted, and the preview of it says so (`fills`). A file that prints no balances lists only
what it lists: a note that looks like one of its lines (nearly its amount and near its day, or the same amount within a
month) waits, and any other counts. Where no file covers a day, a note counts as typed.

No line is guessed. A note that can be one of several unlike lines of its account, more than there are such notes,
waits and is asked about the nearest, then about the next. So does a note that no line of its account stands for while a
line of another account has its amount, way and days, a transfer or a withdrawal apart. Said to be that line, it is
counted once, on the account of the line.

A receipt and a note of one payment (the same account, amount and way, at most 3 days apart) are one: the note says
what it was for, and the receipt is what it rests on. A receipt that waits by itself is struck out, or, in a file
without balances, said to be another payment (`alone`).

What these rules leave to be answered the model judges first (`matches`, job `book.match`, after a file is read and
after a note is typed): another amount or day, a note that a statement covers, several candidates, a receipt of no known
account. It is shown each record with the lines of its currency and way within a month, at most 8. A line that it is
sure of is attached and the transaction says so (`judged`), to be taken apart like any other; else the record stays
for the person. Each answer is a word of the model on the record and the line, so the books follow from the words again
without a call, and a record is asked about again only when a line turns up that it was not asked about. What a person
says beats it. A call that fails stores nothing, so the record is asked about the next time.

A note that waits is shown with the line that it is asked about and with the other lines of its currency and way
within a month, the nearest in amount first, at most 5 of them. A person may say that it is any of these (`pair`), or
put its amount or day right (`amount`, `day`), as they may of any note that no line stands for. A note or an added
thing that waits can also be said to be of another account that holds money in its currency (`account`).

A person answers a note that waits: it is the line that it may be, or it is not (`pair`). Once it is, the note takes the
line's amount and day, and what the person says of its category, split, amount or day holds for the one transaction. A
split or a category that was said of the line before the note is typed gives way to the note. Splitting the line off
(`alone`) keeps it off. Deleting the statement gives the note its own amount and day back, under the same id. A note
of a transfer between own accounts that says a line on each side books each side on its own day, and what arrived short
is to confirm.

Cash taken out of a bank is spending to confirm on its day. An account of cash is one that a person made, of which there
is no file but receipts and into which they put nothing: what a note or a receipt says it paid, within 31 days after a
withdrawal, is taken out of
the withdrawals, so the money is not spent twice, and only what is more than was taken out is new. Money that they note
they put into such an account is not spent, and is paid from there.

An opening balance that a person types is an entry of the account against the opening balances, at the start of its day.
Those of many accounts can be typed at once. Typing one of an account again replaces it. Where it is of a day up to the first balance that a file prints, the printed one has it
already: the books make up the difference, so both are as said.

Money that was typed and that no file lists moved all the same: it is counted when the books check the balances that a
file prints, so what a person typed can explain a difference. A few cents are written off with an entry of the account against a
spending or an income, on the day that the list of what is open shows for the difference. An account that a person typed on stays, also when no file
gives rise to it now.

Before a note is kept, `POST /journal-entries/preview` says what the books would make of it: that it is a line of a
file, that it would wait, or that it would count as typed. It runs the books with one more note and writes nothing, so
there is no second rule to differ.

## Days without a statement

A note may know its month alone (`month_only`). It is kept as the last day of the month, stands for a line of that
month, and counts where the statements do not cover all of it.

A person can also note what an account changed by over a month or months (`note_total`): of an account that holds money
or that money is owed on, not of securities, one for a month. Where the printed balances do not say every day of those
months, from the first of the account to its last, what the records of the account in them, the rows of statements too,
do not add up to is booked as unexplained on their last day; else the total is kept and not used. Where the days that
no statement says are all before the first one, it is booked before that day: the first printed balance has the change
already, and what the account held before the months is worked back from it.

What no record says is an entry of its account against an unexplained account: money in, or out, and no income or
spending of any label. It is worked out with the books and nobody can say anything of it. That is also what two printed
balances leave unsaid.

## Accounts that a person makes or changes

Files and categories give rise to accounts; a person can make one too, of any type, and it is there with nothing on it.
Of every account, a person can change the name, give it a code and a description, say what kind it is and put it under
another one, never under itself. The kinds are those of its type (`KINDS`): of an asset a bank account or cash, listed
shares and bonds, a fund, shares from an employer, a property that is used or one that is let or held to sell,
retirement savings or insurance with a cash value, money that is owed to them, a tax refund or another asset; of a
liability a card, a loan, a home loan, tax that is owed or another debt; of equity the owner's capital; and of income
and spending what the reports tell apart, as interest, dividends, fees or tax withheld. What the kind changes in a
report is said in the readme of `reporting`; an account of funds takes a purchase and a broker's list as one of shares
does. A person can deactivate an account: the pages then offer it for nothing new - no entry, opening balance, part or file - while what is on it stays in the books and in every
report, and a file of it is still booked. What they said is kept apart from the files and holds when the books are
worked out again; an account of a file is found again by its file when a later file gives it another id. Only an account
that a person made, with no file of it, nothing on it and no draft of it, is deleted; what was part of it moves to where
it was.

## Two accounts that are one

A person can merge a bank account or a card that files are of into another of the same currency (`merge_account`): the
files of both are then of the one that stays, which shows both numbers, and what was typed on the other goes with it.
`unmerge_account` takes it out again; nothing is lost, as the books are worked out from the rows.

## The kind that the model suggests

A person can ask for it when nobody knows the kind of some of what they have or owe. The model reads the name, type and
currency of those accounts (`kinds.py`) and answers with a kind of the list or none. Its answer counts in the reports
like a kind of a file, a person's word goes over it, and taking that word back leaves the suggestion.

## What the files do not say

Where a person said which account a file is of, that holds over its number and its balances, as long as the file that
it was put beside is there. It can also be an account that they made, of the file's currency, also one added when they
were asked: the file, or the receipt, is then of that account, and is a card's or not as the account is.

It is booked and marked to confirm: the account of it is not `confirmed`. That is a payment whose text does not say
what it was for - no party and no purpose, or only a person; money between two printed balances that no row explains,
on a statement or on days that no file covers; a
currency that a file does not name, which is taken to be the base currency of the upload (`extraction`).

A row without a date, a direction or an amount makes no entry, and the list of what is open says of its file how many
there are (a line of an export without a date, and a line that only states a balance, are none of these). A currency without a stored rate is booked in itself,
and is in no total of the base currency.

## Payers and what is open

The payers are listed with what each one is, the most money first: one entry for each payer, direction, currency and
category, with its movements. A person's word on a payer is given by naming one of its rows. Many words can be given at
once.

One list says what a person can still look at: the files that could not be read, those with rows that could not be,
what the files do not say of their currency and account, then by the money, most first, the
differences between printed balances and rows and the lists of holdings that do not add up, the payers that nobody
knows, each with its movements, and the receipts of no known account, of which a person says which account paid, or
that it was cash;
after them
the assets and liabilities that money moved on and that nobody has said the kind of, which only an account that a person
made can be. While a file of the user is still on its way into the books, a payer that nobody has judged is not listed,
and no receipt or note is.
The pages and the chat read this list through `reporting.open_points`, which adds the securities without a value.

## Tables and interface

Tables: `resolutions`, `held_records`, `file_accounts`, `omitted_balances`, `words`, `booked_files`, `looks`, `judge_runs`, `tag_runs`
(one for each time that the model judged labels), and of what a person types `typed_entries`,
`typed_lines`, `account_words`. Import from `wealth_book.book`: `purge`, `Gone`, `file_was_read`, `rebuild`, `refresh_rates`, `say`,
`type_entry`, `add_asset`, `foresee`, `type_trade`, `type_dividend`, `void_entry`, `voided`, `post_entry`, `delete_draft`, `drafts`, `create_account`,
`change_account`, `delete_account`, `made_accounts`, `guessed_kinds`, `set_opening_balances`, `suggest_kinds`, `coverage`, `payer_list`,
`to_confirm`, `differences` (its points of one kind, alone), `questions`, `resolutions`, `rows_of_transactions`, `states`, `acts`, `categorize`, `counterparties`, `split`,
`strike`, `struck`, `keep_apart`, `pair`, `merge`, `add_remark`, `add_photo`, `photo`, `remarks`, `to_cash`,
`put_together`, `restore_entry`, `merge_account`, `unmerge_account`, `link_refund`, `refunds`, `exchange`, `typed_records`,
`balances`, `left_out`, `answer_omitted`, `answer_filing`, `payee_rules`, `forget_rule`, `tag_tree`,
`tagging`, `file_under`, `judge_labels`, `judged`, `undo_judged`,
`merged_accounts`, `correct`, `looked_at`, `undo`, `files_of_accounts`, `booked_files`, `not_booked`, `KINDS`,
`reading_anew`, `holders`, `named_accounts`, `investments_account`, `judge_matches`, `ask_matches`, `keep_matches`,
`matches_judged`, `trade_payments`, `say_of_trade`, `words_held`, `Asked`, `MATCH_JOB`, `MATCH_LINES`, `ALIKE_DAYS`,
`ALIKE_SHARE`, `Category`, `CATEGORIES`, `Answer`, `NewLine`, `Point`, `Question`, `Aspect`, `Act`, `State`, `Share`, `tag_tree`, `add_tag`,
`rename_tag`, `remove_tag`, `file_under`, `tagging`, `filed_counts`, `ask_model_about_tag`, `asked_about`, `tag_asked`,
`tag_not_queued`, `Tag`, `Tree`, `Tagging`, `Filed`. The
steps between the reads and writes of the database are `read_of`, `movements_of` and `books_of` of `wealth_book.book.books`;
`common.testing.measure_books` and `tests/replies` run them.
