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
uv run mypy app tests
uv run alembic upgrade head            # optional: app startup already upgrades
uv run alembic revision -m "message"   # new forward-only migration
```

## Settings

Settings are read from environment variables with the `MEDISTORE_` prefix, or
from `backend/.env`.

| Variable | Default | Purpose |
|---|---|---|
| `MEDISTORE_HOST` | `127.0.0.1` | Bind address. Keep it on localhost only. |
| `MEDISTORE_PORT` | `8000` | Port for manual runs. The desktop shell picks a free port. |
| `MEDISTORE_DATA_DIR` | `%PROGRAMDATA%\Medistore` on Windows | Folder for the database and key file |
| `MEDISTORE_DB_FILENAME` | `medistore.db` | Database file name |
| `MEDISTORE_KEY_FILENAME` | `db.key` | Database key file name |
| `MEDISTORE_BUSY_TIMEOUT_MS` | `5000` | SQLite busy timeout in milliseconds |
| `MEDISTORE_LOG_LEVEL` | `INFO` | Minimum level for the `medistore` logger |
| `MEDISTORE_LOG_MAX_BYTES` | `1000000` | Size in bytes before the log file rotates |
| `MEDISTORE_LOG_BACKUP_COUNT` | `5` | Number of rotated log files to keep |

## Database

- The database runs on SQLCipher through `sqlcipher3`, with WAL journal mode,
  `synchronous = FULL` and foreign keys on.
- On first start the backend creates the data folder, a random 32-byte key file
  (`db.key`) and the encrypted database (`medistore.db`).
- The data folder and everything inside it allow access only to the current
  Windows user and the Administrators group. New files inherit this rule.
  The backend applies it on every start with `icacls`.
- The key file holds the key wrapped with Windows DPAPI (current-user scope),
  base64 encoded with a `MEDISTORE-DPAPI-1` header. The raw key is never stored.
  A copied key file does not open on another Windows account or PC.
- App startup runs `alembic upgrade head`. Migrations are forward-only.

## Logs

- Logs go to `<data_dir>/logs/medistore.log` with Python `logging` and a
  size-based rotating file handler. The folder inherits the restricted data
  folder permissions.
- Logs must hold no personal data: no customer names, addresses, phone
  numbers, prescriptions or health data. A log filter masks phone numbers and
  email addresses as a safety net, using `[redacted-phone]` and
  `[redacted-email]`.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Returns app name, version, database state and schema revision. Returns 503 when the database is not ready. |
| `GET` | `/docs` | Swagger UI for local development |

## Layout

| Path | Purpose |
|---|---|
| `app/main.py` | FastAPI app factory (`create_app`) |
| `app/config.py` | Pydantic settings (`Settings`, `get_settings`) |
| `app/api/` | Routers (`health.py`) |
| `app/common/` | Shared helpers: money in paise, UTC clock, UUIDv7 keys, password hashing, session tokens, request ID |
| `app/domain/` | Business rules: FEFO, GST split, stock ledger, permissions |
| `app/db/` | Engine, key file, declarative base and migration runner |
| `app/jobs/` | Backup, alerts, integrity check |
| `app/audit/` | Hash-chained audit writer |
| `migrations/` | Alembic environment and forward-only version scripts |
| `tests/` | pytest tests |
