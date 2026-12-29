# wealth_book

Upload a pile of statement files, get right reports: balance sheet, income statement, cash flow and holdings.
The design is in [vision.md](vision.md), the rules of work in [AGENTS.md](AGENTS.md).

**Status:** there is no runnable product yet. This repository holds the first package,
[`money`](wealth_book/money/readme.md), and the harness: an invented household with its statements, the local stack
(PostgreSQL and an object store) and CI.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and, for the stack, Docker with Compose.

```bash
make up          # start PostgreSQL and the object store, wait until healthy
make statements  # render the invented household's statements to tmp/statements
make check       # lint, format check, tests
make down        # remove the stack and its data
```

Every name, amount and account number in the test data is invented. The layouts carry the names of
institutions to vary the shape of a statement; no institution issued or endorsed them.

## Licence

[Apache 2.0](LICENSE).
