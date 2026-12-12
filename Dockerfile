# syntax=docker/dockerfile:1
FROM python:3.12-slim AS build

COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

ARG TARGETARCH=amd64
ARG SUPERCRONIC_VERSION=v0.2.52
COPY deploy/install_supercronic.py /tmp/
RUN python /tmp/install_supercronic.py "$SUPERCRONIC_VERSION" "$TARGETARCH" /usr/local/bin/supercronic

FROM python:3.12-slim

RUN useradd --system --uid 10001 --create-home codecivil && mkdir /data && chown codecivil /data
COPY --from=build /usr/local/bin/supercronic /usr/local/bin/supercronic
COPY --from=build /app/.venv /app/.venv
COPY deploy/crontab deploy/worker.sh /app/deploy/
ENV PATH=/app/.venv/bin:$PATH DATA_DIR=/data
USER codecivil
WORKDIR /app
CMD ["/app/deploy/worker.sh"]
