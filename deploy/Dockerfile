FROM python:3.12-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv

RUN groupadd --gid 1001 app \
    && useradd --uid 1001 --gid app --create-home --shell /usr/sbin/nologin app

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-group speech --no-group pron

COPY alembic.ini ./
COPY backend/ backend/
COPY config/ config/
COPY content/ content/
COPY evals/gec_taxonomy.json evals/

RUN chown -R app:app /app

ENV PATH="/app/.venv/bin:$PATH"
ENTRYPOINT ["/bin/sh", "-c", "if [ -d /data ]; then chown -R app:app /data 2>/dev/null || true; fi; exec runuser -u app -- \"$@\"", "sh"]