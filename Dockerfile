FROM python:3.12-slim

# uv (fast, reproducible installs from uv.lock)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1

# Dependency layer first so code edits don't reinstall everything.
COPY pyproject.toml uv.lock ./
RUN uv sync --no-dev --frozen --no-install-project

COPY app ./app

# Amvera health-checks the containerPort; app/main.py serves /health on 8080.
EXPOSE 8080
CMD ["uv", "run", "--no-dev", "python", "-m", "app.main"]
