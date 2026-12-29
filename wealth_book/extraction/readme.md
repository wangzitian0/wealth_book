# extraction

What a file says. So far it owns the file record: it receives an upload, lists a user's files and gives one back
byte for byte. Nothing reads the file yet.

- A file is a PDF, CSV, PNG or JPEG, told by its name, of at most 10 MB.
- The same bytes uploaded again by the same user are a conflict.
- The bytes go to the file store under a key of their own; no database transaction is open meanwhile.

Import from `wealth_book.extraction`: `add_file`, `list_files`, `get_file`, `original`. Each takes the user.
