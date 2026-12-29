.PHONY: up down run check journeys statements

RUNTIME ?= docker
# docker-compose.yml includes the stand-ins file of the installed infra2-sdk.
COMPOSE = TESTKIT_COMPOSE="$$(uv run --locked python -m infra2_sdk.testkit compose-file)" $(RUNTIME) compose
# The settings of the app on that stack, for local runs only.
STACK_ENV = ENVIRONMENT=local_dev DATABASE_URL=postgresql://testkit:testkit-postgres@127.0.0.1:25432/testkit \
	S3_ENDPOINT=http://127.0.0.1:29000 S3_BUCKET=wealth-book S3_ACCESS_KEY=testkit-s3 S3_SECRET_KEY=testkit-s3-secret \
	SECRET_KEY=local-runs-only-local-runs-only-local-runs-only

up:  ## Start PostgreSQL and the object store, wait until both are healthy
	$(COMPOSE) up --detach --wait postgres s3

down:  ## Remove the stack and its data
	$(COMPOSE) down --volumes --remove-orphans

run:  ## Migrate the database of the stack and serve the app on port 8000
	$(STACK_ENV) uv run --locked alembic upgrade head
	$(STACK_ENV) uv run --locked python -c 'from infra2_sdk.storage import S3; S3.from_env().ensure_bucket()'
	$(STACK_ENV) uv run --locked python -m wealth_book.app

check:  ## Lint, format check, tests that need no stack. A stale uv.lock fails here.
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked pytest -q tests --ignore=tests/journeys

journeys:  ## The HTTP journeys, against the stack of `make up`
	uv run --locked pytest -q tests/journeys

statements:  ## Render the invented household's statements to tmp/statements
	uv run --locked python -m common.testing.render_household tmp/statements
