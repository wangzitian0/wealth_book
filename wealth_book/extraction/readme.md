# extraction

What a file says. It owns the file record, the reading of a file and what was read: it receives an upload, lists a
user's files, gives one back byte for byte, and writes down the rows and printed balances of a CSV export or of a
bank or card statement in a PDF or a picture.

## Files

- A file is a PDF, CSV, PNG or JPEG, told by its name, of at most 10 MB.
- The same bytes uploaded again by the same user are a conflict.
- The bytes go to the file store under a key of their own; no database transaction is open meanwhile.
- A file is `uploaded`, `reading`, `read` or `failed`, with the time of that stage. A failed file gives a reason
  that a person can read.

## Reading a CSV file

- The text is UTF-8 or GB18030.
- A model says where things are: the line of the column names, the columns, the words that mean money in or out,
  and the cells above the table that hold the account number and the printed balances. It writes no number and no
  date: each one is read from the cell that it points at.
- Every line below the column names that is not blank is one source row, a total line too. A row keeps the line as
  the file has it (`cells`), and what the line does not say is empty: date, direction, amount, currency.
- A date is read in the format that the model names, else in the common ones, day before month.
- A read adds a reading with its rows and printed balances. Nothing read is edited. The newest reading of a file
  is the one that is shown.
- A file fails when it is not text, has no rows, has no column of dates or of amounts, has no line with both, or
  when the model cannot be used.

## Reading a statement (PDF, PNG, JPEG)

- A model that reads pictures (`LLM_MULTIMODAL_MODEL`) is shown the pages of a PDF, or the picture itself. A scan
  is drawn larger. Three pages go into each call, with page 1 again for its headings before the later ones.
- A PDF of more than 30 pages is not read; no page is left out in silence.
- Here the numbers and dates are the model's: it writes down what a page prints and computes nothing.
- What the page shows to be wrong is put right: a line that only states a balance is no row; a year outside the
  statement period is moved into it; a direction that the running balance contradicts is turned.
- What the holder owes is below zero, so that opening + money in - money out = closing for a card too.
- One account per file, in one currency or several.
- A file fails when it cannot be opened, shows no transaction and no balance, or when the model cannot be used.

## Whether it adds up

For each currency of which both the opening and the closing balance are printed, a file header gives the
difference between the closing balance and the opening one plus the rows. Zero: nothing is missing. A file with a
difference is read all the same.

## Tables and interface

Tables: `files`, `readings` (model, prompt version, account), `source_rows`, `printed_balances`.

Import from `wealth_book.extraction`: `add_file`, `discard`, `list_files`, `get_file`, `original`,
`read`, `rows`, `headers`. All but `read` take the user; `read` takes the file and runs in a worker.
