# platform

Who is asking, and how the process runs. It decides nothing about money, and of the app it imports only `money`.

| Module | What it gives |
|---|---|
| `config` | `config()`: the settings from the environment |
| `database` | `session()`, `Base` and the table mixins, `owned()`: the one place that refuses another user's row |
| `users` | `User` (with SDK `Auth` columns and `api_keys` table), `get_user`, `every_id`, `settings_of`, `update_settings` |
| `files` | `put`, `get` and `delete` of stored bytes under a key; only a person's purge of a file deletes |
| `takeout` | `archive`: all that is stored of one user as a ZIP, the rows of every table that are theirs and the files that the caller names |
| `errors` | `AppError` and its kinds; `api` maps each kind to a status |

The app does not start unless these are set: `ENVIRONMENT`, `DATABASE_URL`, `REDIS_URL`, `S3_ENDPOINT`, `S3_BUCKET`,
`S3_ACCESS_KEY`, `S3_SECRET_KEY`, `PREFECT_API_URL`. The database and the
bucket exist already. `REDIS_KEY_PREFIX` prefixes Redis auth keys (`wealth_book:auth:` unless set). `JOBS_QUEUE` names the queue of the app (`wealth-book` unless set): two apps on one Prefect server
need two names. `REGISTRATION_OPEN` lets more accounts register after the first. `TRUST_PROXY` reads the client address
from the CDN header: nothing else that a client sends names its address. `READ_TIME_LIMIT_SECONDS` (900) bounds the
reading of one file. Only a local or CI app serves `/docs`, `/redoc` and `/openapi.json`. The `LLM_*` variables of the model provider are optional; [`llm`](../llm/readme.md) says what
they do.

## Jobs

A job is queued on the Prefect server after the commit that it depends on. The server keeps it until a worker of
the same queue takes it, also when none runs at that time. A worker is `python -m wealth_book.app worker`; it runs
each job in a process of its own, at most five at once. A job that a stopped or killed worker leaves is not run again
by Prefect: a worker that starts queues every file that is still to be read or booked, also a file that was being read.
It takes it that no other worker reads then.
