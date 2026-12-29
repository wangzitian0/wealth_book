# platform

Who is asking, and how the process runs. It decides nothing about money, and of the app it imports only `money`.

| Module | What it gives |
|---|---|
| `config` | `config()`: the settings from the environment |
| `database` | `session()`, `Base` and the table mixins, `owned()`: the one place that refuses another user's row |
| `users` | `register`, `get_user`, `settings_of`, `update_settings` |
| `auth` | `login` (an unknown email takes as long as a wrong password), `current_user` (FastAPI dependency), the login limit of 5 attempts a minute for each address |
| `files` | `put` and `get` of stored bytes under a key; nothing deletes them |
| `errors` | `AppError` and its kinds; `api` maps each kind to a status |
| `digest` | `text_digest`, `canonical_json_digest` |

The app does not start unless these are set: `ENVIRONMENT`, `DATABASE_URL`, `S3_ENDPOINT`, `S3_BUCKET`,
`S3_ACCESS_KEY`, `S3_SECRET_KEY`, `SECRET_KEY` (at least 32 characters). The database and the bucket exist already.
`REGISTRATION_OPEN` lets more accounts register after the first. `TRUST_PROXY` reads the client address from the CDN
header. The `LLM_*` variables of the model provider are optional; [`llm`](../llm/readme.md) says what they do.
