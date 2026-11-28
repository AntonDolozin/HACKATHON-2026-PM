FROM python:3.13-slim
ARG BUILD_COMMIT=unknown
ARG BUILD_SOURCE_STATE=unknown
ARG ANALYTICS_EXTRAS=none
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/
WORKDIR /workspace/services/python-analytics
ENV UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY services/python-analytics/pyproject.toml services/python-analytics/uv.lock ./
RUN case "$ANALYTICS_EXTRAS" in \
    none) uv sync --locked --no-dev --no-install-project ;; \
    ml) uv sync --locked --no-dev --no-install-project --extra ml ;; \
    llm) uv sync --locked --no-dev --no-install-project --extra llm ;; \
    all) uv sync --locked --no-dev --no-install-project --all-extras ;; \
    *) exit 2 ;; esac
COPY services/python-analytics/analytics_service ./analytics_service
COPY services/python-analytics/scripts ./scripts
COPY contracts /workspace/contracts
RUN BUILD_COMMIT="$BUILD_COMMIT" BUILD_SOURCE_STATE="$BUILD_SOURCE_STATE" python -c "import json,os,pathlib; pathlib.Path('analytics_service/_build.json').write_text(json.dumps({'commit': os.environ['BUILD_COMMIT'], 'sourceState': os.environ['BUILD_SOURCE_STATE']}))"
ENV PATH="/workspace/services/python-analytics/.venv/bin:$PATH" ANALYTICS_HOST=0.0.0.0 ANALYTICS_PORT=8001
EXPOSE 8001
CMD ["python", "-m", "analytics_service"]
