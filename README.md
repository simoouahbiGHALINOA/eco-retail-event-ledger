# eco-retail-event-ledger

A durable event-ledger service using append-only records and deterministic integrity verification.

## Domain

This repository implements retail commerce behavior around products and order records.

## Run

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e '.[dev]'
.venv\Scripts\python -m eco_retail_event_ledger
```

## Architecture

- SQLite persistence
- Explicit domain validation
- Deterministic integrity or ranking logic
- CLI entry point
- Unit tests
- GitHub Actions CI

## Tests

```powershell
.venv\Scripts\python -m unittest discover -s tests -v
ruff check .
```

## Scope

The local service is complete for offline use. External integrations, distributed coordination, and production hosting are deliberately out of scope.
