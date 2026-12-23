.PHONY: help install spell lint format typecheck test check

help:
	@echo "Available targets:"
	@echo "  make install    - Sync dependencies with uv"
	@echo "  make spell      - Spell-check the repository"
	@echo "  make lint       - Run ruff linter"
	@echo "  make format     - Format code with ruff"
	@echo "  make typecheck  - Run mypy and pyright"
	@echo "  make test       - Run pytest"
	@echo "  make check      - lint + typecheck + test"

install:
	uv sync --all-groups

spell:
	cspell .

lint:
	uv run ruff check .

format:
	uv run ruff format .
	uv run ruff check --fix .

typecheck:
	uv run mypy
	uv run pyright

test:
	uv run pytest

check: lint typecheck test
