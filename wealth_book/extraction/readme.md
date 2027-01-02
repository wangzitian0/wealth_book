# extraction

What a file says. It owns the file record, the reading of a file and what was read: it receives an upload, lists a
user's files, gives one back byte for byte, and writes down the rows, printed balances and holdings of a CSV export
or of a statement of a bank, a card or a broker in a PDF or a picture.

## Files

- A file is a PDF, CSV, PNG or JPEG, told by its name, of at most 10 MB.
- A file whose reading takes longer than `READ_TIME_LIMIT_SECONDS` (900) fails and says so.
- The same bytes uploaded again by the same user are a conflict, under any name, also when the file failed.
- A file that its user deletes is listed, shown, given back and counted no more, and its bytes can be uploaded again.
  What was read from it is kept, and it can be restored. Only a person's purge removes a file: its bytes and all that
  was read from it, from every table: the history of its transactions, what was said of its movements and payers
  (remarks and their photos too), and each chat and report package that names it. What another file of the user says
  too stays. A purge that stopped halfway can be asked for again.
- A file that was read, or failed, can be read again from the same bytes. When that succeeds, the new reading takes
  the place of the old one. When it fails, a file that had a reading stays `read` with it and says why; any other one
  is `failed`. Asking while the file waits to be read or is being read is a conflict.
- A person may say of a file the currency of its amounts, which file is of the same account, the bank, card issuer or
  broker that it is from, and what helps to read it: a note, words that the file prints, and pages to look at closely,
  which are drawn larger. It holds over every reading until they say otherwise. The
  rows and headers name that currency only where the file names none; the bank that a person names counts over the
  printed one. The words go to the model that reads the file, as data and not as an instruction.
- Where neither the file nor a person names a currency, its amounts are read in the default currency of the settings,
  else the base currency, as it was when the file was uploaded. That is kept with the file, so a later change of either
  converts them and does not rename them. The rows and headers themselves name none, and a header says so (`currency_unsaid`).
- A PDF that opens only with a password fails and says so. With the password, a copy without it takes its place, is
  read, and is what is given back. The password is used for that alone: it is neither stored nor logged. The same
  locked bytes stay a conflict.
- The bytes go to the file store under a key of their own; no database transaction is open meanwhile.
- A file is `uploaded`, `reading`, `read` or `failed`, with the time of that stage. A failed file gives a reason
  that a person can read.
- The list says of each file when it was uploaded and how many rows its newest reading lists. The Files page sorts
  by the period that a file shows or by the upload, and shows all files, those still being read, those that ask for
  something (failed, a question, or a balance that does not add up) and those that are done.
- A file that a stopped or killed worker was reading, or left waiting, is read when a worker starts. Two jobs for one
  file read it once.

## Reading a CSV file

- The text is UTF-8 or GB18030.
- A model says where things are: the line of the column names, the columns, the words that mean money in or out,
  the column or cell that holds the account number, the cells that hold the printed balances, the institution and
  whether the file is of a card. It writes no amount and no date: each one is read from the cell that it points at.
- Every line below the column names that is not blank is one source row, a total line too. A row keeps the line as
  the file has it (`cells`), with the account numbers of the file cut to their last four, and what the line does not
  say is empty: date, direction, amount, currency.
- A row without a date (a total, a limit, a note), or one that only states a balance, is no transaction: it is not
  counted and the pages do not list it.
- Where the cell of a balance's day shows a range, the opening balance is of its first day and the others of its last.
- A column of account numbers that shows several gives several accounts, and each row is of the one on its line.
- A date is read in the format that the model names, else in the common ones, day before month. A day before 1970
  or after next year is no date: the row keeps the line and has none.
- A file of more than 50000 lines is not read.
- A read adds a reading with its rows and printed balances. Nothing read is edited. The newest reading of a file
  is the one that is shown.
- A list of securities held is read as holdings and not as rows: the model names the columns of symbol, name,
  units, price, value, cost, sector and country or region, and the cell of the day. A line is one holding when it names a security and says how
  many units. Trades are rows.
- A file fails when it is not text, has no rows and no holding, lacks the columns or has no line that fills them, or
  when the model cannot be used.

## Reading a statement (PDF, PNG, JPEG)

- A model that reads pictures (`LLM_MULTIMODAL_MODEL`) is shown the pages of a PDF, or the picture itself. A scan
  is drawn larger. Three pages go into each call, with page 1 again for its headings before the later ones.
- A PDF of more than 30 pages is not read; no page is left out in silence.
- Here the numbers and dates are the model's: it writes down what a page prints and computes nothing. An amount may
  come back as it is printed: with a comma before the decimals (`5.000,00`), with a currency sign, or with `CR` or
  `DR`, which says the direction of a row and the sign of a balance. A date may name its month (`Mar 5, 2026`). The
  same number and date formats are read in the cells of a CSV file.
- What the page shows to be wrong is put right: a line that only states a balance is no row; a year outside the
  statement period is moved into it; a direction that the running balance contradicts is turned.
- What the holder owes is below zero, so that opening + money in - money out = closing for a card too.
- A statement that is not said to be a card, and that adds up only as what is owed, is taken for one. The same figures
  come of a bank account read with every direction swapped, so the model is asked once which of the two it is. Where it
  gives the same answer again, the account stays a debt: code cannot tell.
- The model copies each account number as the page prints it, and the code cuts it to its last four: a model that
  is asked to cut it takes the wrong digits.
- Of a broker it also writes down the securities that a page lists as held: symbol, name, units, price, value,
  cost, currency, whether it is a bond, the printed total of the list and the day of the list. A list that says
  nothing is held is a list too.
- Its printed balances are kept as printed, also a total of the account: which of them is money, `book` says.
- A file may hold several accounts, each in one currency or several. The pages of one account that different calls
  read are put together by the number, or, when a call misread one character of it, by the running balance or by the
  printed balances: neither part adds up alone and the two together do. The rows of a
  supplementary card are of the card that has the balances.
- A picture may be a receipt or a slip of one payment. The model says so, and it gives one row, with the shop or the
  payee as its text, of an account without a number, an institution or balances (`receipt`): the shop is not the bank
  of the account that paid. A screen of a banking app is read as a statement.
- A file fails when it cannot be opened, shows no transaction, no balance and no holding, or when the model cannot
  be used.
- A balance that one number keeps apart under a name of its own is an account of the reading with that name, and the
  total that the pages print over the number goes with it. The model is told the names that the user's earlier
  statements gave, so that a balance keeps its name. A long number inside a name is cut to its last four. A CSV export
  names none.

## Reading again

The printed balances say whether a statement was read right: for each account and currency the opening balance plus
the rows is the closing one, each balance beside a row follows from the one before it, and each row has a date within
the period, an amount and a direction.

- When the opening and closing balance do not prove the rows, because they do not add up or one was not read, the
  model is asked once for the printed balances alone. They fill what the rows were read without, and replace a
  balance only when the file then checks better.
- When a check fails, the model is shown the pages it is about once more, the pages of a PDF drawn larger, with what
  was found wrong. What still fails is shown all pages of its account once more: three passes at most.
- The pages that are shown again may put rows right, but not a printed balance: where the first reading or the reading
  of the balances alone gave one, a later reading may not put a third figure in its place.
- A reading is replaced only by another reading of the file that checks better. It never keeps fewer printed
  balances or holdings, and it has fewer rows only when more of its sums then add up. No amount is changed or made up
  to close a sum: what still does not add up is kept as it was read, and shows as the difference.
- A second look that gives no usable answer, or takes more than what is left of the time of the read, is given up: the
  file is read with what was read before it.

## Whether a list of holdings adds up

Of each list: the units of a line times its price are its value (a bond is priced per 100), and, where all lines are of
one currency, the values add up to the total that the file prints for them. A price is printed rounded, so a line may
differ by 0.01 for each unit or by 0.5% of its value, and the total by 0.05 or by 0.5% of it. What differs by more is
said on the header of the file (`holding_checks`); the list is kept and counted as printed. The model is not asked
again about a list.

## Pictures in a PDF

A statement can name no payee for a cheque that a picture on a later page shows. When the books ask (`look`), the
model is asked which pages show pictures of cheques, deposit slips or receipts, and each of those is read twice: the
whole page, and the pictures cut out of it. Code matches a picture to a row by its number, amount and day; one that
fits no row, or two, is dropped. What it says is kept beside the row - who is on the other side, and what for - and
the row itself stays as it was read. A PDF without a picture costs no call.

## What leaves the machine

Only what goes to the model provider of `LLM_*`, and only to read a file or to say what a payer is.

- Of a CSV file: the first 40 and the last 5 lines, of each at most 64 columns, 80 characters of a cell and 2000 of a
  line, and the short words that repeat in a column. A run of seven digits or more is sent with all but its last four
  as `x`, whether it is the number of an account, of a card or of something else; dates and amounts with a fraction
  stay. E-mail addresses are taken out. Names, descriptions, amounts and balances are sent as the file has them.
- Of a statement: the drawn pages of a PDF, or the picture. They show all that the pages show, whole account numbers,
  names and addresses too: nothing on a picture is masked. A look at pictures sends pages and parts of pages the same
  way.
- A photo is turned as the camera says and sent without what the camera wrote beside it, such as the place.
- Of the books (`book`): the text of one movement of each payer, how often, the total, and the institution and last
  four of its account, with numbers masked as above.

The uploaded files are kept as they are in the file store.

## Accounts

A file has one or more accounts, and each row, printed balance and list of holdings is of one of them. A file
header says of an account:

- the last four letters or digits of its number, or nothing. No more of the number is kept in the database or
  given by the API. The uploaded file itself is kept as it is, and so is what a description prints.
- the name that the file gives the balance, and the total that it prints over the whole number, or nothing.
- the institution as the file names it, or nothing;
- its printed balances, each with its currency: the one that it names, else the one that every movement of the
  account names;
- whether it is a card (`card`) or a bank account: what the file says, the name of the institution, or a balance
  that is owed at both ends;
- the list of holdings it prints (`listed`), or nothing.

A header also says the days that the file shows of the account (`start`, `end`): those of its printed balances, else
of its first and last row, else that of its list of holdings.

## Whether it adds up

For each account and each currency of which both the opening and the closing balance are printed, a file header
gives the difference between the closing balance and the opening one plus the rows. Zero: nothing is missing. A
file with a difference is read all the same.

## Tables and interface

Tables: `files`, `readings` (model, prompt version), `reading_accounts`, `source_rows`, `printed_balances`,
`source_holdings`, `row_pictures`, and `reading_runs`: each attempt to read a file, also a failed one, with what went
with it.

Import from `wealth_book.extraction`: `add_file`, `unlock`, `say_of`, `queue_again`, `put_back`, `delete_file`, `discard`, `set_aside`, `everything_read`,
`restore_file`, `purge_file`, `list_files`, `get_file`, `original`, `pages`, `page`, `read`, `look`, `latest_readings`, `rows`, `headers`, `attempts`,
`sources`, `Source`, `earlier_rows`, `row_counts`, `is_reading`, `owner_of`, `take_back`, `accounts_in`. `read`, `look`, `owner_of` and `take_back`
run in a worker; `accounts_in` takes the bytes of one file; the others take the user.
