.PHONY: help lint test test-ingestion test-physics ingest frontend-check clean

help:
	@echo "Targets: lint, test, test-ingestion, test-physics, ingest, frontend-check"

lint:
	ruff check backend
	mypy backend

test:
	pytest backend/tests

test-ingestion:
	pytest backend/tests/test_ingestion.py

test-physics:
	pytest backend/tests/test_physics.py

ingest:
	python3 -m backend.ingestion.fetch_hanoi

frontend-check:
	cd frontend && npx tsc --noEmit && npm run build
