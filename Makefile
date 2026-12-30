.PHONY: up stack down run check journeys statements web web-types web-check web-journey

RUNTIME ?= docker
# The commits that the secret scan reads: those that this branch adds to main. CI reads every commit after a merge.
SECRET_LOG ?= origin/main..HEAD
# docker-compose.yml includes the stand-ins file of the installed infra2-sdk. Its Prefect server is in a profile.
COMPOSE = TESTKIT_COMPOSE="$$(uv run --locked python -m infra2_sdk.testkit compose-file)" $(RUNTIME) compose --profile prefect
# The settings of the app on that stack, for local runs only.
STACK_ENV = ENVIRONMENT=local_dev DATABASE_URL=postgresql://testkit:testkit-postgres@127.0.0.1:25432/testkit \
	REDIS_URL=redis://:testkit-redis@127.0.0.1:26379/0 \
	S3_ENDPOINT=http://127.0.0.1:29000 S3_BUCKET=wealth-book S3_ACCESS_KEY=testkit-s3 S3_SECRET_KEY=testkit-s3-secret \
	PREFECT_API_URL=http://127.0.0.1:24200/api

up:  ## The app on http://localhost:3000: the stack, the server and the web pages, built from this tree
	$(COMPOSE) up --detach --build --wait postgres redis s3 prefect worker server web

stack:  ## Start PostgreSQL, Redis, the object store, the Prefect server and a worker built from this tree
	$(COMPOSE) up --detach --build --wait postgres redis s3 prefect worker

down:  ## Remove the stack and its data
	$(COMPOSE) down --volumes --remove-orphans

run:  ## Migrate the database of the stack and serve the API on port 8000
	$(STACK_ENV) uv run --locked python -m infra2_sdk.delivery start-schema --metadata wealth_book.platform.database:Base.metadata --import wealth_book.api --alembic-config alembic.ini
	$(STACK_ENV) uv run --locked python -c 'from infra2_sdk.storage import S3; S3.from_env().ensure_bucket()'
	$(STACK_ENV) uv run --locked python -m wealth_book.app

check:  ## Lint, format, manifest, tests that need no stack, secret scan, workflow lint. A stale uv.lock fails here.
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked python -m infra2_sdk.config check wealth_book.platform.config:Config --json env.manifest.json --source wealth_book
	uv run --locked pytest -q tests --ignore=tests/journeys
	@command -v gitleaks >/dev/null || { echo "gitleaks is missing. Install it: apt-get install gitleaks, brew install gitleaks, or go install github.com/zricethezav/gitleaks/v8@v8.18.4" >&2; exit 1; }
	git rev-list $(SECRET_LOG) >/dev/null
	gitleaks detect --source . --log-opts="$(SECRET_LOG)" --redact --no-banner --exit-code 1
	gitleaks protect --source . --redact --no-banner --exit-code 1
	gitleaks protect --source . --staged --redact --no-banner --exit-code 1
	@command -v actionlint >/dev/null || { echo "actionlint is missing. Install it: brew install actionlint, or go install github.com/rhysd/actionlint/cmd/actionlint@v1.7.9" >&2; exit 1; }
	actionlint

# Four side by side. Each journey is named when it starts, and again with its time when it ends; the slowest are
# listed last. One that runs for 240 s has its stacks printed: it says where it hangs.
journeys:  ## The HTTP journeys, against the stack of `make up` or `make stack`. JOURNEYS_AREA=books: those of one CI job
	uv run --locked pytest -v tests/journeys --ignore=tests/journeys/web -n 4 --dist worksteal --durations=15 -o faulthandler_timeout=240 --junitxml=tmp/journeys.xml

statements:  ## Render the invented household's statements to tmp/statements
	uv run --locked python -m common.testing.render_household tmp/statements

web:  ## Serve the web pages on port 3000 as they are edited, with the API of `make run`
	cd frontend && npm ci && npm run dev

web-types:  ## Write the types of the web pages from the OpenAPI schema of the server
	mkdir -p tmp
	$(STACK_ENV) uv run --locked python -c 'import json; from wealth_book.app import create_app; print(json.dumps(create_app().openapi()), file=open("tmp/openapi.json", "w"))'
	cd frontend && npm ci && npx openapi-typescript ../tmp/openapi.json -o src/lib/api/schema.ts

# The committed types must be what the server says today: else the type check holds the pages against an old API.
web-check: web-types  ## The types, lint, type check and build of the web pages
	git diff --exit-code -- frontend/src/lib/api/schema.ts
	cd frontend && npm run lint && npm run typecheck && npm run build

web-journey:  ## The browser journey, against the stack, on the pages that `make web-check` built
	uv run --locked --group web pytest -v tests/journeys/web -n 2 --dist worksteal -o faulthandler_timeout=240
