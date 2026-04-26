.PHONY: doc docs docs-test check test build

doc:
	uv run python tools/docs_check.py

docs: doc

docs-test: doc

check:
	uv run macro-studio --check

test: docs-test check
	uv run pytest

build:
	uv build --wheel
