# wealth_book

Upload a pile of statement files, get right reports: balance sheet, income statement, cash flow and holdings.
The design is in [vision.md](vision.md), the rules of work in [AGENTS.md](AGENTS.md).

**Status:** a person can register, sign in and upload a statement file, and the file is kept. A worker reads it
with the help of a model - a CSV export, or a statement of a bank, a card or a broker in a PDF or a picture - and
its rows, printed balances and holdings can be fetched. The rows are then booked as balanced entries without anyone
pressing anything, and the balance sheet, the income statement, the cash flow statement and the holdings add them up
in the base currency, with exchange rates that are fetched. What no statement says - property, a loan,
restricted stock - a person types, and the balance sheet has it from that day. A person can also type journal entries
of their own and void them. The web pages show that, in English or in Chinese: sign in, upload, the reports.
A chat answers questions in plain words about the books, the files and their rows, also what no page shows at once.
A picture of a receipt or of a screen of a banking app is read too.
The packages are [`money`](wealth_book/money/readme.md), [`platform`](wealth_book/platform/readme.md),
[`extraction`](wealth_book/extraction/readme.md), [`llm`](wealth_book/llm/readme.md),
[`ledger`](wealth_book/ledger/readme.md), [`book`](wealth_book/book/readme.md),
[`pricing`](wealth_book/pricing/readme.md), [`portfolio`](wealth_book/portfolio/readme.md),
[`reporting`](wealth_book/reporting/readme.md),
[`assistant`](wealth_book/assistant/readme.md) and
[`api`](wealth_book/api/readme.md). The web pages are in [`frontend`](frontend/readme.md).

## Run it

Needs [uv](https://docs.astral.sh/uv/) and, for the stack, Docker with Compose; for the web pages also Node 22.

```bash
make up          # the whole app on http://localhost:3000, built from this tree
make stack       # only PostgreSQL, the object store, the Prefect server and the worker
make run         # migrate the database of the stack and serve the API on port 8000 (API list at /docs)
make web         # serve the web pages on port 3000 as they are edited, with the API of `make run`
make statements  # render the invented household's statements to tmp/statements
make journeys    # the HTTP journeys, against the stack; JOURNEYS_AREA=books for those of one CI job
make check       # lint, the tests that need no stack, secret scan, workflow lint; needs gitleaks and actionlint
make web-check   # the web pages: types against the API, lint, type check, build
make web-journey # the browser journey, after `make web-check` and `uv run --group web playwright install chromium`
make down        # remove the stack and its data
```

The server reads no file itself: the `worker` of the stack does. It takes the model provider from the `LLM_*`
variables of the shell that runs `make up` ([`llm`](wealth_book/llm/readme.md)); run `make up` again after a change
of the code or of those variables.

The product has to meet the user cases of
[`user_cases.yaml`](common/testing/data/user_cases.yaml). A journey that proves one is marked
`@pytest.mark.uc("UC-NN")`, and the job summary of CI says how many cases the HTTP journeys proved.

CI runs the journeys by area, and the name of a check says the area: `API journeys: books`. The areas and their files
are the matrices in [`ci.yml`](.github/workflows/ci.yml); a new journey file runs in the area that names no files.

After a change of a prompt, run `uv run --locked python -m common.testing.measure_books` with the `LLM_*` variables
set. It puts the invented household through the real reader and booking, without a stack, and prints how far the books
and the reports are from its ledger.

Every name, amount and account number in the test data is invented. The layouts carry the names of
institutions to vary the shape of a statement; no institution issued or endorsed them.

## Licence

[Apache 2.0](LICENSE).
