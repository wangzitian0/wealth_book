# extraction

What a file says. It owns the file record, the reading of a file and what was read: it receives an upload, lists a
user's files, gives one back byte for byte, and writes down the rows of a CSV file.

## Files

- A file is a PDF, CSV, PNG or JPEG, told by its name, of at most 10 MB.
- The same bytes uploaded again by the same user are a conflict.
- The bytes go to the file store under a key of their own; no database transaction is open meanwhile.
- A file is `uploaded`, `reading`, `read` or `failed`, with the time of that stage. A failed file gives a reason
  that a person can read. Only CSV files are read so far; the others stay `uploaded` and say so.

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

Tables: `files`, `readings` (model, prompt version, account), `source_rows`, `printed_balances`.

Import from `wealth_book.extraction`: `add_file`, `can_read`, `discard`, `list_files`, `get_file`, `original`,
`read`, `rows`, `headers`. All but `read` take the user; `read` takes the file and runs in a worker.
