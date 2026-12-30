# The image of the server and of the worker: the app, its migrations and its locked dependencies.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --compile-bytecode
COPY alembic.ini ./
COPY wealth_book wealth_book
COPY migrations migrations
ARG GIT_COMMIT_SHA=unknown
ENV PATH=/app/.venv/bin:$PATH PREFECT_HOME=/tmp/prefect GIT_COMMIT_SHA=${GIT_COMMIT_SHA}
USER nobody
CMD ["python", "-m", "wealth_book.app", "worker"]
