.PHONY: install db migrate ingest report lint test check

install:
	uv sync

db:
	docker compose up -d postgres

migrate:
	uv run codecivil migrate

ingest:
	uv run codecivil ingest

report:
	uv run codecivil report

lint:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy

test:
	uv run pytest

check: lint test
