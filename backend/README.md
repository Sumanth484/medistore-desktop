# Medistore backend

FastAPI service for the Medistore desktop app. It listens on `127.0.0.1` only.
Only this process touches the encrypted SQLite database.

## Stack

- Python 3.12 (set in `.python-version`)
- FastAPI, Pydantic v2, pydantic-settings
- SQLAlchemy 2.0 (synchronous) and Alembic
- sqlcipher3 for database encryption
- argon2-cffi for password hashing
- uv for packages, Ruff for lint and format, mypy in strict mode, pytest and Hypothesis

## Commands

Run from the `backend/` folder.

```bash
uv sync               # create .venv and install pinned packages
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run alembic revision -m "message"   # new migration in migrations/versions/
uv run alembic upgrade head
```

## Layout

| Path | Purpose |
|---|---|
| `app/main.py` | FastAPI app factory (`create_app`) |
| `app/api/` | Routers |
| `app/domain/` | Business rules: FEFO, GST split, stock ledger, permissions |
| `app/db/` | Models, session and database setup |
| `app/jobs/` | Backup, alerts, integrity check |
| `app/audit/` | Hash-chained audit writer |
| `migrations/` | Alembic environment and forward-only version scripts |
| `tests/` | pytest tests |
