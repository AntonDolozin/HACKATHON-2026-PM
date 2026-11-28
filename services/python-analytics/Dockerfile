FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/
WORKDIR /workspace/services/python-analytics
ENV UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY services/python-analytics/pyproject.toml services/python-analytics/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY services/python-analytics/analytics_service ./analytics_service
COPY services/python-analytics/scripts ./scripts
COPY contracts /workspace/contracts
ENV PATH="/workspace/services/python-analytics/.venv/bin:$PATH" ANALYTICS_HOST=0.0.0.0 ANALYTICS_PORT=8001
EXPOSE 8001
CMD ["python", "-m", "analytics_service"]
