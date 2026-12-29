# wealth_book

Upload a pile of statement files, get right reports: balance sheet, income statement, cash flow and holdings.
The design is in [vision.md](vision.md), the rules of work in [AGENTS.md](AGENTS.md).

**Status:** a person can register, sign in and upload a statement file, and the file is kept. Nothing reads it yet.
The packages are [`money`](wealth_book/money/readme.md), [`platform`](wealth_book/platform/readme.md),
[`extraction`](wealth_book/extraction/readme.md), [`llm`](wealth_book/llm/readme.md) and
[`api`](wealth_book/api/readme.md).

## Run it

Needs [uv](https://docs.astral.sh/uv/) and, for the stack, Docker with Compose.

```bash
make up          # start PostgreSQL and the object store, wait until healthy
make run         # migrate the database and serve the app on port 8000 (API list at /docs)
make statements  # render the invented household's statements to tmp/statements
make journeys    # the HTTP journeys, against the stack
make check       # lint, format check, the tests that need no stack
make down        # remove the stack and its data
```

Every name, amount and account number in the test data is invented. The layouts carry the names of
institutions to vary the shape of a statement; no institution issued or endorsed them.

## Licence

[Apache 2.0](LICENSE).
