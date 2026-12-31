.PHONY: demo test lint eval

PORT ?= 8000

## Build the Python package for the browser and serve the demo.
demo:
	uv run python scripts/build_demo.py
	uv run python -m http.server $(PORT) --bind 127.0.0.1 --directory demo

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

## Measure the planner and write eval/results/ (several minutes).
eval:
	uv run python scripts/evaluate.py
