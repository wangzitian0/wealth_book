# api

How the outside speaks to the app. A route checks its input, calls one function and shapes the answer.

| Route | What it does |
|---|---|
| `POST /auth/register` | create the account |
| `POST /auth/login` | answer a token and set it as an HttpOnly cookie |
| `POST /auth/logout` | drop the cookie |
| `GET /auth/me` | who is signed in |
| `GET /settings`, `PATCH /settings` | base currency, reporting standard, token budget of a second look |
| `POST /files` | upload one file (multipart field `file`); it is queued for reading |
| `GET /files` | the user's files, newest first, with stage, reason and whether they are in the books (`limit`, `offset`) |
| `GET /files/{id}`, `GET /files/{id}/content` | one file, and its bytes |
| `POST /files/{id}/reading` | read the file again, after a failure or because it was read wrongly (`202`) |
| `DELETE /files/{id}` | take the file away; what it brought leaves the books and the reports |
| `GET /source-rows` | the lines read from the user's files, file by file (`limit`, `offset`) |
| `GET /file-headers` | for each account of each file read: last four of its number, institution, card or not, printed balances, and whether its rows add up to them |
| `GET /accounts` | the accounts of the books with their files and balances, of one day when `as_of` is given |
| `GET /journal-entries` | the entries, day by day, with their lines (`limit`, `offset`) |
| `GET /resolutions` | for each row in the books: its own account, its event, and the other side of a transfer (`limit`, `offset`) |
| `GET /to-confirm` | the one list of what is open: files that could not be read, then money that no row explains and payers that nobody knows, most money first |
| `PUT /judgements` | a person's category for a row or for its payer; `null` takes it back |
| `PUT /exchange-rates` | the rate of a currency on a day, in the base currency |
| `GET /reports/balance-sheet` | at the end of `as_of_date` (today) |
| `GET /reports/income-statement` | from `start_date` (1 January) to `end_date` (today) |
| `GET /reports/cash-flow` | the same period |

An upload that cannot be queued answers `503` and records nothing; a second reading that cannot be queued leaves the
file as it was.

A request body holds at most a 10 MB file and 64 KiB around it: a larger one is `413`, before the login is looked
at and also when it comes without a `Content-Length`. A body that declares itself too large is answered by the framework
in plain text, not with the error body of the app.

Every route but register, login and logout needs a login: `Authorization: Bearer <token>` or the cookie. A write by
cookie from a page of another host is `403`. Too many logins or registrations are `429`. Another
user's id is `404`. Every error has the body `{error_id, detail, request_id}`, and an input error does not repeat
what was sent. `/health` and `/api/health` come from the SDK.
