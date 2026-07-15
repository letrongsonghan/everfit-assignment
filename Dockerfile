# syntax=docker/dockerfile:1
FROM python:3.12-slim

# uv for fast, reproducible installs (from the official distroless image).
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies first (cached layer), using only the lockfiles.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# App code + knowledge base (baked in so the image is self-contained).
COPY app ./app
COPY knowledge-base ./knowledge-base
COPY README.md ./README.md

EXPOSE 8000
CMD ["uv", "run", "--no-dev", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
