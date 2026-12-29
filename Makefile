.PHONY: up down check statements

RUNTIME ?= docker
# docker-compose.yml includes the stand-ins file of the installed infra2-sdk.
COMPOSE = TESTKIT_COMPOSE="$$(uv run --locked python -m infra2_sdk.testkit compose-file)" $(RUNTIME) compose

up:  ## Start PostgreSQL and the object store, wait until both are healthy
	$(COMPOSE) up --detach --wait postgres s3

down:  ## Remove the stack and its data
	$(COMPOSE) down --volumes --remove-orphans

check:  ## Lint, format check, pin test. A stale uv.lock fails here.
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked pytest -q tests/tooling

statements:  ## Render the invented household's statements to tmp/statements
	uv run --locked python -m common.testing.render_household tmp/statements
