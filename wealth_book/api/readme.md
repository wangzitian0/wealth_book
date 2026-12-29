# api

How the outside speaks to the app. A route checks its input, calls one function and shapes the answer.

| Route | What it does |
|---|---|
| `POST /auth/register` | create the account |
| `POST /auth/login` | answer a token and set it as an HttpOnly cookie |
| `POST /auth/logout` | drop the cookie |
| `GET /auth/me` | who is signed in |
| `GET /settings`, `PATCH /settings` | base currency, reporting standard, token budget of a second look |
| `POST /files` | upload one file (multipart field `file`) |
| `GET /files` | the user's files, newest first (`limit`, `offset`) |
| `GET /files/{id}`, `GET /files/{id}/content` | one file, and its bytes |

A request body holds at most a 10 MB file and 64 KiB around it: a larger one is `413`, before the login is looked
at and also when it comes without a `Content-Length`.

Every route but register, login and logout needs a login: `Authorization: Bearer <token>` or the cookie. Another
user's id is `404`. Every error has the body `{error_id, detail, request_id}`, and an input error does not repeat
what was sent. `/health` and `/api/health` come from the SDK.
