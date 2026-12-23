# Local Database Access and Diagnostic Queries

## 1. How the local database works

Medistore does not use PostgreSQL, MySQL, MongoDB, Prisma or Docker. There is
no `docker-compose.yml` and no `.env.example` file in the repository.
Configuration comes from environment variables with the `MEDISTORE_` prefix or
`backend/.env` (optional) via `pydantic-settings`
(`backend/app/config.py`; documented in `backend/README.md`).

| Item | Value | Source |
|---|---|---|
| Data folder (Windows) | `%PROGRAMDATA%\Medistore` (normally `C:\ProgramData\Medistore`) | `app/config.py:default_data_dir` |
| Data folder (other OS) | `~/.local/share/medistore` | same |
| Override data folder | `MEDISTORE_DATA_DIR` | `app/config.py` |
| Database file | `<data_dir>/medistore.db` (SQLCipher-encrypted) | `db_filename` |
| Database key file | `<data_dir>/db.key` (header `MEDISTORE-DPAPI-1`, base64 DPAPI blob) | `app/db/keys.py` |
| App-managed backup passphrase | `<data_dir>/backup.key` (DPAPI-wrapped) | `app/domain/backups.py` |
| Backups | `<data_dir>/backups/medistore-YYYYMMDD-HHMMSS.mdb` plus `.json` sidecar | `app/domain/backups.py` |
| Pre-upgrade copies | `<data_dir>/backups/pre-upgrade-<revision>.mdb` | `app/db/migrate.py` |
| Restore safety copies | `<data_dir>/backups/safety-before-restore-*.mdb` | `app/domain/backups.py` |
| Logs | `<data_dir>/logs/medistore.log` (rotating, 1 MB × 5 by default) and `backend-console.log` / `backend-startup.log` from the desktop shell | `app/logging_setup.py`, `desktop/main.py` |
| Connection | In-process SQLAlchemy engine on `sqlcipher3.dbapi2`, `NullPool`; no TCP port | `app/db/engine.py` |
| Pragmas per connection | `PRAGMA key = "x'<hex>'"`, `cipher_memory_security=ON`, `busy_timeout=5000`, `foreign_keys=ON`, `journal_mode=WAL`, `synchronous=FULL` | `app/db/engine.py` |
| Key protection | Random 32-byte key wrapped with Windows DPAPI current-user scope; only the same Windows account can unwrap it; folder permissions restricted with `icacls` to current user and Administrators | `app/db/keys.py`, `app/db/permissions.py` |
| UUID storage | SQLAlchemy `Uuid` on SQLite stores 32-char hex strings (no dashes) | `app/db/models.py` |
| Datetime storage | UTC, stored naive, returned aware | `app/db/types.py`, `app/common/clock.py` |
| Money | integer paise everywhere (`*_paise` columns) | `app/db/models.py` |
| Migrations | Alembic, forward-only; current head `0012_inventory_control`; run automatically on backend start | `app/db/migrate.py`, `migrations/versions/` |

`MEDISTORE_` settings (from `backend/README.md` and `app/config.py`):
`MEDISTORE_HOST`, `MEDISTORE_PORT`, `MEDISTORE_DATA_DIR`,
`MEDISTORE_DB_FILENAME`, `MEDISTORE_KEY_FILENAME`,
`MEDISTORE_BUSY_TIMEOUT_MS`, `MEDISTORE_LOG_LEVEL`,
`MEDISTORE_LOG_MAX_BYTES`, `MEDISTORE_LOG_BACKUP_COUNT`,
`MEDISTORE_SESSION_IDLE_MINUTES`, `MEDISTORE_SESSION_HOURS`,
`MEDISTORE_MAX_FAILED_LOGIN_ATTEMPTS`, `MEDISTORE_ACCOUNT_LOCK_MINUTES`,
`MEDISTORE_LOW_STOCK_THRESHOLD_BASE`, `MEDISTORE_JOBS_ENABLED`,
`MEDISTORE_JOBS_STARTUP_DELAY_SECONDS`, `MEDISTORE_JOBS_INTERVAL_MINUTES`,
`MEDISTORE_TRIAL_DAYS`, `MEDISTORE_LICENCE_PUBLIC_KEY_HEX`,
`MEDISTORE_UPDATE_PUBLIC_KEY_HEX`. The desktop shell also reads
`MEDISTORE_UI_URL` and sets `MEDISTORE_FRONTEND_DIST_DIR`,
`MEDISTORE_STARTUP_LOG`.

## 2. How to connect locally

### 2.1 Recommended path: read-only copy with a small Python script

`sqlcipher3` is installed in the backend environment. There is no `sqlcipher`
CLI in the repository and `sqlite3` cannot read an encrypted file.

1. **Stop the app** or accept that copying a WAL database while it is running
   may miss recent transactions. For diagnostics only, make a copy of the
   database and its WAL files to a temporary folder.
2. Run a script with the backend virtual environment. The script reads
   `db.key`, unwraps it with Windows DPAPI using `app.db.keys.unprotect_key`,
   opens the copy, and sets `PRAGMA query_only = ON`.

Save this file outside the repository, for example
`C:\Users\<you>\Desktop\medistore_query.py`:

```python
"""Read-only query helper for a copy of the Medistore SQLCipher database."""
import base64
import shutil
import sqlite3  # noqa: F401  (not used; kept for clarity)
import sys
import tempfile
from pathlib import Path

from sqlcipher3 import dbapi2 as sqlcipher_dbapi

from app.config import get_settings
from app.db.keys import FILE_HEADER, unprotect_key


def open_copy() -> "sqlcipher_dbapi.Connection":
    settings = get_settings()
    lines = settings.key_path.read_text(encoding="ascii").splitlines()
    if len(lines) < 2 or lines[0].strip() != FILE_HEADER:
        raise SystemExit("db.key is not a Medistore DPAPI key file.")
    key_hex = unprotect_key(base64.b64decode(lines[1].strip())).hex()
    temp_dir = Path(tempfile.mkdtemp(prefix="medistore-query-"))
    target = temp_dir / "medistore-copy.db"
    shutil.copy2(settings.database_path, target)
    for suffix in ("-wal", "-shm"):
        extra = settings.database_path.with_name(settings.database_path.name + suffix)
        if extra.exists():
            shutil.copy2(extra, temp_dir / (target.name + suffix))
    connection = sqlcipher_dbapi.connect(str(target))
    connection.execute(f'PRAGMA key = "x\'{key_hex}\'"')
    connection.execute("PRAGMA query_only = ON")
    return connection


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit('Usage: python medistore_query.py "SELECT ..."')
    connection = open_copy()
    try:
        cursor = connection.execute(sys.argv[1])
        columns = [item[0] for item in cursor.description or []]
        if columns:
            print(" | ".join(columns))
        for row in cursor.fetchall():
            print(" | ".join(str(value) for value in row))
    finally:
        connection.close()


if __name__ == "__main__":
    main()
```

Run it from the backend folder:

```powershell
cd backend
uv run --frozen python C:\Users\<you>\Desktop\medistore_query.py "SELECT COUNT(*) FROM product"
```

Notes:

- The query helper only works for the Windows user account that owns `db.key`.
  A copied key file does not unwrap on another account or computer.
- Opening the live database directly while the app runs can conflict with
  locks. The copy approach avoids this.
- The helper opens the copy in read-only mode; it cannot change the database.
- On first backend start, the data folder permissions are restricted to the
  current user and Administrators (`.gitignore` excludes `*.db`, `*.key`,
  `backups/`, `logs/`).

### 2.2 Opening a backup file (`.mdb`)

A backup is a standalone SQLCipher database encrypted with a passphrase, not
with the DPAPI key:

- For a manual backup, use the passphrase given to `POST /backups` or the
  app-managed passphrase from `GET /backups/passphrase` (also shown in
  System -> Backup and restore -> "Show app passphrase").
- For a scheduled backup, use the app-managed passphrase from
  `GET /backups/passphrase` or unwrap `<data_dir>/backup.key` the same way as
  `db.key`.

Adapt the helper: skip `unprotect_key`, copy the `.mdb` file, open with
`sqlcipher3.dbapi2.connect(copy_path)` and run
`PRAGMA key = '<passphrase>'`; then `PRAGMA query_only = ON`. The `.json`
sidecar next to the `.mdb` is plain JSON and can be opened in any text editor
or read with `python -m json.tool`.

### 2.3 API alternatives

Many checks are easier through the running API with an Owner token:

- `GET /health` — DB and schema revision.
- `GET /system/diagnostics` — row counts, DB size, licence, latest backup.
- `GET /system/integrity` — DB integrity, stock vs ledger, audit chain.
- `GET /audit/verify` — hash chain check.
- `GET /backups` — backup list from sidecars.
- `GET /reports/...` — aggregated numbers.

## 3. Safe read-only diagnostic queries

All queries below are valid SQLite/SQLCipher SQL for this schema. Run them
through the helper in section 2.1 (wrap in double quotes on Windows
PowerShell or use a `.sql` file with `cursor.executescript` if you prefer).

### 3.1 Row counts across all core tables

Explicit core table counts:

```sql
SELECT 'role' AS table_name, COUNT(*) AS row_count FROM role
UNION ALL SELECT 'permission', COUNT(*) FROM permission
UNION ALL SELECT 'role_permission', COUNT(*) FROM role_permission
UNION ALL SELECT 'user', COUNT(*) FROM "user"
UNION ALL SELECT 'user_session', COUNT(*) FROM user_session
UNION ALL SELECT 'audit_log', COUNT(*) FROM audit_log
UNION ALL SELECT 'setting', COUNT(*) FROM setting
UNION ALL SELECT 'app_meta', COUNT(*) FROM app_meta
UNION ALL SELECT 'manufacturer', COUNT(*) FROM manufacturer
UNION ALL SELECT 'salt', COUNT(*) FROM salt
UNION ALL SELECT 'tax_rate', COUNT(*) FROM tax_rate
UNION ALL SELECT 'product', COUNT(*) FROM product
UNION ALL SELECT 'product_composition', COUNT(*) FROM product_composition
UNION ALL SELECT 'pack_unit', COUNT(*) FROM pack_unit
UNION ALL SELECT 'batch', COUNT(*) FROM batch
UNION ALL SELECT 'stock_ledger', COUNT(*) FROM stock_ledger
UNION ALL SELECT 'number_series', COUNT(*) FROM number_series
UNION ALL SELECT 'supplier', COUNT(*) FROM supplier
UNION ALL SELECT 'purchase_invoice', COUNT(*) FROM purchase_invoice
UNION ALL SELECT 'purchase_invoice_line', COUNT(*) FROM purchase_invoice_line
UNION ALL SELECT 'supplier_payment', COUNT(*) FROM supplier_payment
UNION ALL SELECT 'purchase_return', COUNT(*) FROM purchase_return
UNION ALL SELECT 'purchase_return_line', COUNT(*) FROM purchase_return_line
UNION ALL SELECT 'sale_invoice', COUNT(*) FROM sale_invoice
UNION ALL SELECT 'sale_invoice_line', COUNT(*) FROM sale_invoice_line
UNION ALL SELECT 'sale_payment', COUNT(*) FROM sale_payment
UNION ALL SELECT 'sale_return', COUNT(*) FROM sale_return
UNION ALL SELECT 'sale_return_line', COUNT(*) FROM sale_return_line
UNION ALL SELECT 'customer', COUNT(*) FROM customer
UNION ALL SELECT 'customer_payment', COUNT(*) FROM customer_payment
UNION ALL SELECT 'customer_ledger', COUNT(*) FROM customer_ledger
UNION ALL SELECT 'cash_shift', COUNT(*) FROM cash_shift
UNION ALL SELECT 'cash_movement', COUNT(*) FROM cash_movement
UNION ALL SELECT 'stock_count', COUNT(*) FROM stock_count
UNION ALL SELECT 'stock_count_line', COUNT(*) FROM stock_count_line
ORDER BY table_name;
```

List actual tables in the database:

```sql
SELECT name FROM sqlite_master
WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
ORDER BY name;
```

### 3.2 Trace one user's relational data graph

Start with the user and role:

```sql
SELECT u.id, u.username, u.full_name, r.name AS role_name,
       u.is_active, u.must_change_password, u.failed_login_count,
       u.locked_until, u.last_login_at, u.created_at
FROM "user" AS u
JOIN role AS r ON r.id = u.role_id
WHERE u.username = 'neha';
```

Then replace `<USER_HEX_ID>` with the `id` value returned (32 hex characters):

```sql
-- Active and past sessions
SELECT id, created_at, last_seen_at, expires_at, revoked_at
FROM user_session
WHERE user_id = '<USER_HEX_ID>'
ORDER BY created_at DESC;

-- Audit entries by this user
SELECT seq, created_at, action, entity_type, entity_id, summary
FROM audit_log
WHERE user_id = '<USER_HEX_ID>'
ORDER BY seq DESC
LIMIT 50;

-- Sales created or finalised by this user
SELECT id, invoice_no, sale_date, status, total_paise, paid_paise, finalised_at
FROM sale_invoice
WHERE created_by = '<USER_HEX_ID>' OR finalised_by = '<USER_HEX_ID>'
ORDER BY sale_date DESC;

-- Sales where this user supervised a scheduled sale
SELECT id, invoice_no, sale_date, supervisor_username
FROM sale_invoice
WHERE supervisor_user_id = '<USER_HEX_ID>';

-- Stock movements posted by this user
SELECT l.created_at, l.movement_type, l.quantity_delta, l.balance_after,
       l.reason, b.batch_no, p.name AS product_name
FROM stock_ledger AS l
JOIN batch AS b ON b.id = l.batch_id
JOIN product AS p ON p.id = l.product_id
WHERE l.created_by = '<USER_HEX_ID>'
ORDER BY l.created_at DESC
LIMIT 50;

-- Cash shifts opened or closed by this user, with movements
SELECT id, counter_name, status, opening_float_paise, opened_at, closed_at,
       expected_cash_paise, counted_cash_paise, difference_paise
FROM cash_shift
WHERE opened_by = '<USER_HEX_ID>' OR closed_by = '<USER_HEX_ID>'
ORDER BY opened_at DESC;
```

To trace a customer's full graph:

```sql
-- Replace <CUSTOMER_HEX_ID>
SELECT id, name, phone, credit_limit_paise, is_active
FROM customer WHERE id = '<CUSTOMER_HEX_ID>';

SELECT entry_date, entry_type, amount_paise, balance_after, reference_type,
       reference_id, note
FROM customer_ledger
WHERE customer_id = '<CUSTOMER_HEX_ID>'
ORDER BY created_at;

SELECT id, received_on, amount_paise, mode, reference, note
FROM customer_payment
WHERE customer_id = '<CUSTOMER_HEX_ID>'
ORDER BY received_on;

SELECT id, invoice_no, sale_date, total_paise, paid_paise
FROM sale_invoice
WHERE customer_id = '<CUSTOMER_HEX_ID>'
ORDER BY sale_date;
```

(`sale_invoice.customer_id` has no foreign key; this query shows the logical
link.)

### 3.3 Licence, trial, payment and audit records

There is no subscription or webhook data in this application. The closest
records are the licence/trial settings, local payment tables and audit entries:

```sql
-- Licence and trial state stored as settings
SELECT key, value, updated_at, updated_by
FROM setting
WHERE key IN ('licence', 'licence_trial_started');

-- Backup-related settings (target folders)
SELECT key, value FROM setting WHERE key = 'backup_targets';

-- Sale payments (local, no gateway)
SELECT sp.mode, COUNT(*) AS payment_count, SUM(sp.amount_paise) AS total_paise
FROM sale_payment AS sp
JOIN sale_invoice AS si ON si.id = sp.invoice_id
WHERE si.status = 'finalised'
GROUP BY sp.mode
ORDER BY sp.mode;

-- Supplier and customer payments
SELECT mode, COUNT(*) AS payment_count, SUM(amount_paise) AS total_paise
FROM supplier_payment GROUP BY mode;

SELECT mode, COUNT(*) AS payment_count, SUM(amount_paise) AS total_paise
FROM customer_payment GROUP BY mode;

-- Cash expenses and withdrawals per shift
SELECT cs.id, cs.counter_name, cs.status,
       COALESCE(SUM(CASE WHEN cm.movement_type = 'expense' THEN cm.amount_paise END), 0) AS expenses_paise,
       COALESCE(SUM(CASE WHEN cm.movement_type = 'withdrawal' THEN cm.amount_paise END), 0) AS withdrawals_paise
FROM cash_shift AS cs
LEFT JOIN cash_movement AS cm ON cm.shift_id = cs.id
GROUP BY cs.id
ORDER BY cs.opened_at DESC;

-- Licence, backup, update and login audit entries
SELECT seq, created_at, username, action, entity_type, entity_id, summary
FROM audit_log
WHERE action LIKE 'licence.%'
   OR action LIKE 'backup.%'
   OR action LIKE 'update.%'
   OR action LIKE 'auth.%'
ORDER BY seq DESC
LIMIT 50;
```

Webhook logs, subscription rows, invoices to tenants and payment-gateway
events do not exist in the schema. `[TODO / UNCLEAR IN CODE]` (no subscription
or webhook tables).

### 3.4 Orphaned records, integrity and stuck processes

Run these checks on the read-only copy:

```sql
-- SQLite structural integrity and foreign-key consistency
PRAGMA integrity_check;
PRAGMA foreign_key_check;

-- Batches whose quantity differs from the stock ledger total
SELECT b.id, b.batch_no, p.name AS product_name, b.qty_on_hand,
       COALESCE(SUM(l.quantity_delta), 0) AS ledger_qty
FROM batch AS b
JOIN product AS p ON p.id = b.product_id
LEFT JOIN stock_ledger AS l ON l.batch_id = b.id
GROUP BY b.id
HAVING b.qty_on_hand <> COALESCE(SUM(l.quantity_delta), 0);

-- Sale invoices pointing to a missing customer (no FK on this column)
SELECT si.id, si.invoice_no, si.customer_id
FROM sale_invoice AS si
WHERE si.customer_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM customer AS c WHERE c.id = si.customer_id);

-- Negative batch stock (should be prevented by check constraint and ledger guard)
SELECT id, batch_no, qty_on_hand FROM batch WHERE qty_on_hand < 0;

-- Ledger balance_after not matching a running total for a batch
SELECT batch_id, id, created_at, quantity_delta, balance_after
FROM stock_ledger
WHERE id IN (
  SELECT l.id
  FROM stock_ledger AS l
  WHERE l.balance_after <> (
    SELECT COALESCE(SUM(l2.quantity_delta), 0)
    FROM stock_ledger AS l2
    WHERE l2.batch_id = l.batch_id
      AND (l2.created_at < l.created_at OR (l2.created_at = l.created_at AND l2.id <= l.id))
  )
);

-- Customer credit ledger negative or mismatched balances
SELECT id, customer_id, entry_date, entry_type, amount_paise, balance_after
FROM customer_ledger
WHERE balance_after < 0;

-- Stock counts stuck in draft or reviewed for more than 7 days
SELECT id, rack, status, created_at, counted_at, reviewed_at, reconciled_at
FROM stock_count
WHERE status IN ('draft', 'reviewed')
  AND created_at < datetime('now', '-7 days');

-- Open cash shifts older than 24 hours
SELECT id, counter_name, opened_at
FROM cash_shift
WHERE status = 'open'
  AND opened_at < datetime('now', '-1 day');

-- Held bills older than 7 days with no finalisation
SELECT id, request_key, sale_date, customer_name, total_paise, updated_at
FROM sale_invoice
WHERE status = 'held'
  AND updated_at < datetime('now', '-7 days');

-- Sessions past expiry that were never revoked (job or login may have missed them)
SELECT id, user_id, created_at, last_seen_at, expires_at
FROM user_session
WHERE revoked_at IS NULL
  AND expires_at < datetime('now');

-- Audit sequence gaps (seq must be 1..N without gaps)
SELECT a.seq
FROM audit_log AS a
LEFT JOIN audit_log AS prev ON prev.seq = a.seq - 1
WHERE a.seq > 1 AND prev.seq IS NULL;

-- Duplicate logical keys that the database does not stop by constraint
SELECT lower(batch_no), expiry_date, COUNT(*)
FROM purchase_invoice_line
GROUP BY product_id, lower(batch_no), expiry_date
HAVING COUNT(*) > 1;
```

Note on time columns: the backend stores datetimes as naive UTC text/date via
SQLAlchemy, and `datetime('now')` in SQLite is UTC, so these comparisons are
consistent. The audit hash chain itself is checked by
`GET /audit/verify` or `GET /system/integrity`; recomputing SHA-256 in SQL is
not practical because the hash covers canonical JSON fields in
`backend/app/audit/service.py`.

## 4. Reset, seed and migration commands

Run backend commands from `backend/`. All listed commands keep the repository
unchanged except for the database folder you target.

### 4.1 Apply migrations

The backend runs `alembic upgrade head` on every start
(`app/db/migrate.py:upgrade_to_head`). Manual command:

```bash
cd backend
uv run --frozen alembic upgrade head
```

Create a new forward-only migration (for developers):

```bash
uv run --frozen alembic revision -m "message"
```

Current migration chain (from `migrations/versions/`):
`0001_initial` (app_meta) -> `0002_users_roles_sessions` ->
`0003_audit_log` -> `0004_shop_settings` -> `0005_catalogue` ->
`0006_stock_ledger` -> `0007_purchases` -> `0008_billing` ->
`0009_sales_returns` -> `0010_customers_credit` -> `0011_cash_shifts` ->
`0012_inventory_control` (head).

Before a schema upgrade, startup writes `pre-upgrade-<revision>.mdb` into the
backups folder. There are no downgrade instructions or reverse migrations in
the workflow (forward-only rule in `README.md`).

### 4.2 Seed sample data

`backend/scripts/seed_sample_data.py` adds realistic sample data through the
real API in-process with a temporary Owner session. It needs no Owner
password, is safe to repeat (it adds only missing records and prints
`[INFO] Products exist. Adding only the sample records that are missing.` when
products already exist), and creates a manual backup with passphrase
`Medistore@2026` at the end.

```bash
cd backend
uv run --frozen python scripts/seed_sample_data.py
```

It uses the normal data folder (`%PROGRAMDATA%\Medistore` on Windows) unless
`MEDISTORE_DATA_DIR` is set. Sample staff logins have password `Sample@1234`:
`priya` (Manager), `arjun` (Pharmacist), `neha` (Cashier), `vikram`
(Inventory).

Use it for a QA database with:

```powershell
$env:MEDISTORE_DATA_DIR = "$env:TEMP\medistore-qa"
cd backend
uv run --frozen python scripts/seed_sample_data.py
```

The script prints table row counts at the end after checking the database
read-only.

### 4.3 Reset the local database for fresh manual testing

Use a temporary `MEDISTORE_DATA_DIR` for tests instead of deleting the real
shop data. To reset a QA folder:

1. Stop the backend and desktop shell.
2. Move or delete the QA folder. All state of this app lives there: database,
   `-wal`/`-shm` files, `db.key`, `backup.key`, `backups/`, `logs/`.

PowerShell (QA folder only; adjust the path):

```powershell
# Ensure no Medistore process is running
Get-Process Medistore, MedistoreBackend -ErrorAction SilentlyContinue

# Move the QA data folder aside instead of deleting it
$qa = "$env:TEMP\medistore-qa"
if (Test-Path $qa) { Rename-Item $qa "$qa-old-$(Get-Date -Format yyyyMMdd-HHmmss)" }

# Start again with a clean folder
$env:MEDISTORE_DATA_DIR = $qa
cd backend
uv run --frozen uvicorn app.main:app --host 127.0.0.1 --port 8000
```

3. On first start the backend creates the folder, writes a new `db.key` with
   DPAPI, creates `medistore.db`, runs all migrations, and seeds roles and
   permissions. Create the first Owner again with `POST /setup/owner` or the
   "First-time setup" screen.

Warning: deleting the real `%PROGRAMDATA%\Medistore` folder removes the shop
database and the DPAPI key; the data cannot be recovered without a backup.
Never delete or replace `db.key` for a database you still need. To reset real
data safely, take a manual backup first (System -> Backup and restore or
`POST /backups`) and keep the backup file and passphrase off the computer, or
restore an earlier backup with `POST /backups/restore` / the UI.

Tests use temporary folders automatically: `backend/tests/conftest.py`
creates `Settings(data_dir=tmp_path / "data", jobs_enabled=False)` for each
test, so `uv run --frozen pytest -q` never touches the real database.

### 4.4 Build and packaging commands (reference)

Not database commands; listed for completeness:

```powershell
# from repository root
.\packaging\build.ps1                 # frontend build + PyInstaller + Inno Setup
.\packaging\build.ps1 -SkipInstaller  # app folders only
```

Output installer: `packaging/output/MedistoreSetup-0.1.0.exe`.
`build.ps1` looks for Inno Setup 6 by default; set
`$env:INNO_SETUP_COMPILER` to the full `ISCC.exe` path when Inno Setup is in a
different location.
