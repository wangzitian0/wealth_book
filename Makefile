.PHONY: up down run check journeys statements

RUNTIME ?= docker
# docker-compose.yml includes the stand-ins file of the installed infra2-sdk. Its Prefect server is in a profile.
COMPOSE = TESTKIT_COMPOSE="$$(uv run --locked python -m infra2_sdk.testkit compose-file)" $(RUNTIME) compose --profile prefect
# The settings of the app on that stack, for local runs only.
STACK_ENV = ENVIRONMENT=local_dev DATABASE_URL=postgresql://testkit:testkit-postgres@127.0.0.1:25432/testkit \
	S3_ENDPOINT=http://127.0.0.1:29000 S3_BUCKET=wealth-book S3_ACCESS_KEY=testkit-s3 S3_SECRET_KEY=testkit-s3-secret \
	SECRET_KEY=local-runs-only-local-runs-only-local-runs-only PREFECT_API_URL=http://127.0.0.1:24200/api

up:  ## Start PostgreSQL, the object store, the Prefect server and a worker built from this tree
	$(COMPOSE) up --detach --build --wait postgres s3 prefect worker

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

# Four side by side. Each journey is named when it starts, and again with its time when it ends; the slowest are
# listed last. One that runs for 240 s has its stacks printed: it says where it hangs.
journeys:  ## The HTTP journeys, against the stack of `make up`
	uv run --locked pytest -v tests/journeys -n 4 --dist worksteal --durations=15 -o faulthandler_timeout=240

statements:  ## Render the invented household's statements to tmp/statements
	uv run --locked python -m common.testing.render_household tmp/statements
