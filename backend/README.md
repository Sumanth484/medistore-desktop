# Medistore backend

FastAPI service for the Medistore desktop app. It listens on `127.0.0.1` only.
Only this process touches the encrypted SQLite database.

## Stack

- Python 3.12 (set in `.python-version`)
- FastAPI, Pydantic v2, pydantic-settings
- SQLAlchemy 2.0 (synchronous) and Alembic
- sqlcipher3 for database encryption
- argon2-cffi for password hashing
- cryptography for Ed25519 licence and update signatures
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
| `MEDISTORE_SESSION_IDLE_MINUTES` | `5` | Idle minutes before a session locks |
| `MEDISTORE_SESSION_HOURS` | `12` | Maximum session length in hours |
| `MEDISTORE_MAX_FAILED_LOGIN_ATTEMPTS` | `5` | Failed logins before the account locks |
| `MEDISTORE_ACCOUNT_LOCK_MINUTES` | `15` | Lock time after failed logins |
| `MEDISTORE_LOW_STOCK_THRESHOLD_BASE` | `10` | Low-stock alert level in base units |
| `MEDISTORE_JOBS_ENABLED` | `true` | Run the background scheduler thread |
| `MEDISTORE_JOBS_STARTUP_DELAY_SECONDS` | `15` | Wait before the first scheduled job pass |
| `MEDISTORE_JOBS_INTERVAL_MINUTES` | `60` | Minutes between scheduled job passes |
| `MEDISTORE_TRIAL_DAYS` | `30` | Trial length before a licence is needed |
| `MEDISTORE_LICENCE_PUBLIC_KEY_HEX` | development key | Public key that checks licence files |
| `MEDISTORE_UPDATE_PUBLIC_KEY_HEX` | development key | Public key that checks update packages |
| `MEDISTORE_LICENSING_SERVER_URL` | `https://licensing.medistore.local` | Central licensing HTTPS endpoint |
| `MEDISTORE_LICENSING_PUBLIC_KEY_HEX` | development key | Public key that verifies MDL2 and MDD1 certificates |
| `MEDISTORE_LICENSING_DEVELOPMENT` | `false` | Permit HTTP only for localhost licensing development |
| `MEDISTORE_LICENSING_REVALIDATE_INTERVAL_HOURS` | `24` | Best-effort online revalidation interval |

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
| `POST` | `/setup/owner` | First-run only: creates the Owner account. Returns 409 when a user exists. |
| `POST` | `/auth/login` | Checks credentials and returns a bearer token (valid 12 hours). |
| `POST` | `/auth/logout` | Revokes the bearer token. |
| `GET` | `/auth/me` | Current user, role and permission codes. |
| `POST` | `/auth/unlock` | Unlocks an idle-locked session with the password. |
| `GET`/`POST` | `/users` | List or create staff accounts (admin permission). |
| `PATCH` | `/users/{id}` | Change name, role or active state (admin permission). |
| `POST` | `/users/{id}/reset-password` | Reset a staff password and end its sessions (admin permission). |
| `POST` | `/users/{id}/unlock` | Clear a failed-login lock (admin permission). |
| `GET` | `/roles` | List roles with permissions (admin permission). |
| `PUT` | `/roles/{id}/permissions` | Replace role permissions (admin permission). |
| `GET` | `/audit` | Newest audit entries first, `limit` up to 200 (admin permission). |
| `GET` | `/audit/verify` | Checks the full audit hash chain and returns the head hash (admin permission). |
| `GET` | `/settings` | All shop settings groups with defaults for unsaved groups (any signed-in user). |
| `GET` | `/settings/{group}` | One settings group (any signed-in user). |
| `PUT` | `/settings/{group}` | Replace one settings group (admin permission, owner only). |
| `GET` | `/catalogue/products` | List or search products by name or salt (any signed-in user). `search`, `include_inactive`. |
| `GET` | `/catalogue/products/duplicate-check?name=` | Similar active products, to warn before saving (any signed-in user). |
| `GET` | `/catalogue/products/{id}` | One product with salts and pack units (any signed-in user). |
| `POST` | `/catalogue/products` | Create a product with salts and pack units (catalogue permission). |
| `PATCH` | `/catalogue/products/{id}` | Edit a product, deactivate or replace its salts (catalogue permission). |
| `POST` | `/catalogue/products/{id}/pack-units` | Add a pack unit with factor and optional unique barcode (catalogue permission). |
| `PATCH`/`DELETE` | `/catalogue/pack-units/{id}` | Edit or remove a pack unit (catalogue permission). |
| `GET` | `/catalogue/barcode/{barcode}` | Find the product and pack for a barcode (any signed-in user). |
| `GET`/`POST`/`PATCH` | `/catalogue/manufacturers`, `/catalogue/salts` | Master lists. Reads for any signed-in user, writes need catalogue permission. |
| `GET` | `/catalogue/tax-rates` | Dated GST rate table (any signed-in user). |
| `POST`/`PATCH` | `/catalogue/tax-rates[/{id}]` | Add or end-date a GST rate (owner only). |
| `GET` | `/catalogue/number-series` | Document number series per financial year (any signed-in user). |
| `POST`/`PATCH` | `/catalogue/number-series[/{id}]` | Add or edit a number series (owner only). `next_number` only moves forward. |
| `GET` | `/stock/batches` | List batches. Filter by `product_id`, `search` and `in_stock_only` (any signed-in user). |
| `POST` | `/stock/batches` | Create a batch with optional opening stock (catalogue permission; opening stock also needs stock adjust permission). |
| `GET`/`PATCH` | `/stock/batches/{id}` | Read or edit MRP and purchase rate of a batch (read for any user, edit needs catalogue permission). |
| `GET` | `/stock/ledger` | Recent ledger rows. Filter by `product_id`, `batch_id` and `limit` (any signed-in user). |
| `POST` | `/stock/adjustments` | Post a manual stock adjustment with a reason code and reason. Above 50000 paise value needs the Owner (stock adjust permission). |
| `POST` | `/stock/batches/{id}/quarantine` | Move a batch to quarantine with a reason. Quarantined batches cannot be sold (stock adjust permission). |
| `POST` | `/stock/batches/{id}/release` | Release a quarantined batch back to sellable stock (stock adjust permission). |
| `GET`/`POST` | `/stock/counts` | List stock counts or start a draft count for one rack (list any user, create needs catalogue permission). |
| `GET` | `/stock/counts/{id}` | Read one stock count with lines and differences (any signed-in user). |
| `PUT` | `/stock/counts/{id}/counts` | Record counted quantities on a draft count (catalogue permission). |
| `POST` | `/stock/counts/{id}/review` | Review a fully counted draft (catalogue permission). |
| `POST` | `/stock/counts/{id}/reconcile` | Post adjustments for differences on a reviewed count (stock adjust permission; above 50000 paise value needs the Owner). |
| `GET` | `/stock/recall` | Search a batch number in stock, purchase lines and finalised sales (any signed-in user). |
| `GET`/`POST` | `/suppliers` | List and create suppliers with balance (reads for any signed-in user, writes need post purchases permission). |
| `GET`/`PATCH` | `/suppliers/{id}` | Read or edit one supplier (write needs post purchases permission). |
| `GET`/`POST` | `/suppliers/{id}/payments` | List or record supplier payments (write needs post purchases permission). |
| `GET`/`POST` | `/purchases/invoices` | List or post purchase invoices with stock inward (write needs post purchases permission). |
| `GET` | `/purchases/invoices/{id}` | One purchase invoice with lines (any signed-in user). |
| `GET`/`POST` | `/purchases/returns` | List or post purchase returns with debit notes (write needs post purchases permission). |
| `GET` | `/purchases/dues` | Supplier dues and ageing buckets (any signed-in user). `as_of` date filter. |
| `POST` | `/sales/invoices` | Save and finalise a bill with payments (bill permission). Same `request_key` returns the first result. |
| `GET` | `/sales/invoices` | List finalised bills. Filter by `from_date` and `to_date` (any signed-in user). |
| `GET` | `/sales/invoices/{id}` | One bill with lines and payments (any signed-in user). |
| `GET`/`POST` | `/sales/held-bills` | List or hold a bill without stock change (write needs bill permission). |
| `PUT`/`DELETE` | `/sales/held-bills/{id}` | Change or discard a held bill (bill permission). |
| `POST` | `/sales/held-bills/{id}/finalise` | Finalise a held bill with payments and optional supervisor sign-in (bill permission). |
| `GET` | `/sales/h1-register` | Schedule H1 sales register rows. Filter by `from_date` and `to_date` (any signed-in user). |
| `POST` | `/sales/returns` | Post a credit note for a finalised sale invoice (cancel or refund permission). Same `request_key` returns the first note. |
| `GET` | `/sales/returns` | List credit notes. Filter by `invoice_id`, `from_date` and `to_date` (any signed-in user). |
| `GET` | `/sales/returns/{id}` | One credit note with lines (any signed-in user). |
| `GET`/`POST` | `/customers` | List or create customers with balance and available credit (write needs bill permission). |
| `GET`/`PATCH` | `/customers/{id}` | Read or edit a customer, credit limit and active state (write needs bill permission). |
| `GET`/`POST` | `/customers/{id}/payments` | List or record customer collections (write needs bill permission). |
| `GET` | `/customers/{id}/ledger` | Customer credit ledger, newest first (any signed-in user). |
| `GET` | `/customers/ageing` | Customer dues by age bucket. `as_of` date filter (any signed-in user). |
| `GET`/`POST` | `/cash-shifts` | List shifts or open a shift with a float (write needs bill permission). |
| `GET` | `/cash-shifts/current` | Open shift for a counter. `counter_name` defaults to `Main` (any signed-in user). |
| `GET` | `/cash-shifts/{id}` | One shift with totals (any signed-in user). |
| `POST` | `/cash-shifts/{id}/close` | Close a shift with counted cash and optional note (bill permission). |
| `GET`/`POST` | `/cash-shifts/{id}/movements` | List or record an expense or withdrawal on an open shift (write needs bill permission). |
| `GET` | `/alerts` | Stock alerts: low stock, expiry in 30/60/90 days, expired and non-moving. `as_of` date filter (any signed-in user). |
| `GET` | `/reports/sales-summary` | Finalised sales and credit-note totals. `from_date`, `to_date`, `user_id` filters (any signed-in user). |
| `GET` | `/reports/purchases-summary` | Purchase invoice and return totals. `from_date`, `to_date`, `supplier_id` filters (any signed-in user). |
| `GET` | `/reports/gst-summary` | Output and input GST by rate (any signed-in user). |
| `GET` | `/reports/profit` | Management profit view from batch cost and cash expenses (cost and profit permission). |
| `GET` | `/reports/stock-valuation` | Stock on hand valued at batch cost (cost and profit permission). |
| `GET` | `/reports/staff-sales` | Finalised sales totals by staff member (any signed-in user). |
| `GET` | `/reports/{report}/export` | Export one report as `csv`, `xlsx` or `pdf` with the `format` query parameter. |
| `GET`/`POST`/`DELETE` | `/backups[/{file_name}]` | List, create or delete encrypted database backups (owner only). |
| `GET` | `/backups/passphrase` | Show the app-managed backup passphrase so the owner can write it down (owner only). |
| `POST` | `/backups/verify` | Check a backup passphrase, integrity and schema revision (owner only). |
| `POST` | `/backups/restore` | Replace the live database with a verified backup (owner only). Reload the window after it. |
| `GET` | `/licence/bootstrap` | Public localhost bootstrap status, device ID and fingerprint hint. |
| `GET` | `/licence` | Signed-in licence state, grace/read-only status and validation timestamp. |
| `POST` | `/licence/activate` | Machine-bound activation key request before owner setup. |
| `POST` | `/licence/activate-owner` | Owner-only licence key change for the current device. |
| `POST` | `/licence/revalidate` | Owner-triggered online licence revalidation. |
| `POST` | `/updates/verify` | Check an offline signed update package (owner only). |
| `GET` | `/system/integrity` | Database, stock ledger and audit chain check (owner only). |
| `GET` | `/system/diagnostics` | Counts and health summary with no personal data (owner only). |
| `POST` | `/jobs/run` | Run one integrity, session cleanup and optional backup pass now (owner only). |
| `GET` | `/docs` | Swagger UI for local development |

## Accounts and sessions

- Default roles: Owner, Manager, Pharmacist, Cashier and Inventory, seeded on
  startup with the blueprint default permissions. Roles are editable; the
  Owner role always keeps the administer permission.
- Passwords use Argon2id. Session tokens are random and only their SHA-256 hash
  is stored.
- A session locks after 5 idle minutes and ends after 12 hours. A disabled
  account fails on every request and its sessions are revoked.
- After 5 failed logins the account locks for 15 minutes. The owner can unlock
  it.
- At least one active Owner account always remains.

## Shop settings

Settings are stored in the `setting` table as validated JSON groups. Any
signed-in user can read them. Only the owner (admin permission) can change
them, and every change writes an audit entry with field names only.

| Group | Fields |
|---|---|
| `shop_profile` | Shop name, address lines, city, state, 6-digit pincode, phone, email |
| `gst` | GSTIN (15 characters, standard format; saved in uppercase) |
| `drug_licences` | Retail and wholesale licence numbers with optional valid-until dates |
| `invoice_layout` | Paper size `80mm`, `A4` or `A5`, copies 1 to 3, header and footer notes, display flags for GSTIN, licence numbers, prescriber and batch expiry |
| `printers` | Invoice, report and label printer names |
| `backup_targets` | Local, USB and cloud backup folders |

## Catalogue

- `product` stores the brand, type (`medicine` or `other`), manufacturer, base
  unit, HSN code, schedule and GST rate in basis points (12% = 1200).
- Medicines need a schedule (`OTC`, `H`, `H1` or `X`), an HSN code of 4 to 8
  digits and at least one salt with strength. Other goods cannot have a
  schedule or salts.
- `pack_unit` holds pack names (`strip`, `box`), a positive factor in base
  units and an optional barcode that is unique across all packs.
- `tax_rate` stores dated GST rates. A product rate must be active in this
  table today. Periods for the same rate cannot overlap. The rate value and
  start date never change; only the name and end date do.
- `number_series` stores a prefix, width and next number per document type
  and financial year (1 April to 31 March). The next number only moves
  forward.
- New permission `catalogue.manage` is granted to Owner, Manager, Pharmacist
  and Inventory. Cashier can read the catalogue but not edit it. Tax rates and
  number series are owner only.

## Stock ledger and batches

- A `batch` is one product from one maker with a batch number, expiry date,
  MRP (in paise), purchase rate (in paise) and quantity on hand in base units.
  Batch number and expiry are unique for each product.
- `stock_ledger` is append-only. Each row stores a signed quantity change in
  base units, the balance after the change, the movement type, an optional
  reference and a reason. Rows are never changed or removed.
- Movement types: `opening`, `purchase`, `sale_return`, `adjustment_in` add
  stock. `purchase_return`, `sale`, `adjustment_out`, `expiry_writeoff` and
  `damage` remove stock.
- Every movement runs in one write transaction with the batch balance update.
  A movement that would make stock negative is rejected.
- Manual adjustments need the `stock.adjust` permission and a reason.
  Creating a batch needs `catalogue.manage`; adding opening stock also needs
  `stock.adjust`.

## Purchases and suppliers

- A `supplier` stores name, optional phone, GSTIN and address. Names are
  unique without regard to case.
- A `purchase_invoice` is posted in one transaction with its lines. Duplicate
  supplier invoice numbers are rejected for the same supplier, without regard
  to case. Internal invoice numbers come from the `purchase_invoice` number
  series (created on first use, per financial year).
- Each invoice line adds paid and free quantity to a batch through the stock
  ledger with movement type `purchase`. If the product already has that batch
  number and expiry, stock merges into the same batch. Free units share the
  line cost, so the batch effective cost per base unit is lower.
- Line tax uses the line GST rate in basis points, rounded half up to the
  nearest paisa. Invoice totals are the sum of the lines.
- A supplier balance is invoices minus payments minus purchase returns.
  Payments cannot be more than the balance. Payment modes: cash, bank, upi,
  cheque, other.
- A `purchase_return` makes a debit note from the `debit_note` number series,
  removes stock with movement type `purchase_return`, and can return only up
  to the quantity left on the invoice line (paid plus free).
- Supplier dues use age buckets of 0 to 30, 31 to 60, 61 to 90 and over 90
  days from the invoice date. Payments and returns reduce the oldest invoice
  first.
- Supplier reads are open to any signed-in user. Writes need `purchases.post`.

## Billing and prescriptions

- Prices are tax-inclusive: the MRP includes GST. A line discount lowers the
  line amount, and the taxable value is back-calculated with half-up rounding.
  The tax splits into CGST and SGST when the customer state matches the shop
  state in `shop_profile` (or is empty). It goes to IGST when the states differ.
- Each line picks the earliest-expiry batch with stock that is not expired on
  the sale date (FEFO). Choosing another batch needs `batch_override_reason`.
  The selling price cannot be above the batch MRP. Stock moves only when the
  bill is finalised, as ledger type `sale`.
- A finalised bill never changes. A held bill can be changed or discarded.
  Finalising it gives an invoice number from the `sales_invoice` number series
  for the financial year of the sale date.
- `request_key` is unique on a bill. Sending the same key again returns the
  first bill, so a double click never saves twice. Finalising a finalised bill
  also returns the same invoice.
- Payments can be split across modes: cash, card, upi, bank, cheque or other.
  For a walk-in sale the payment rows must add up to the bill total. With a
  customer, a shortfall goes to customer credit if it fits the credit limit.
  The invoice stores `paid_paise` and `customer_id`.
- Schedule H, H1 and X lines need the `sales.sell_scheduled` permission, the
  prescriber name and the prescriber registration number. Schedule H1 and X
  also need the patient name (stored as `customer_name`). A Cashier needs
  another user with `sales.sell_scheduled` to approve a scheduled sale by
  sign-in on finalise.
- Discount limits use the role: Cashier 10%, Pharmacist 20%. Owner and Manager
  have `sales.discount_above_limit` and no limit. A role without that
  permission is also capped at 10% by default.
- The Schedule H1 register lists finalised H1 lines with patient, prescriber,
  quantity, batch and sale date.
- Bill reads are open to any signed-in user. Writes need `sales.bill`.

## Returns and credit notes

- A `sale_return` is a credit note against one finalised sale invoice. Every
  return line points at a line of that invoice and can return up to the
  quantity still left on the line across all earlier returns.
- The refund amount uses the original line amounts and tax rate. Partial
  returns take a proportional share; the last return of a line uses the exact
  remainder, so all returns of a line add up to the sold amount.
- Tax split stays with the original invoice: CGST and SGST for a local sale,
  IGST for an inter-state sale.
- Each line has `restock`. When true, stock goes back to the batch with ledger
  type `sale_return`. When false, the goods stay out of sellable stock.
- A return needs `refund_mode` (cash, card, upi, bank, cheque, other or
  credit) and a reason. A `credit` refund needs a sale to a customer and
  reduces the customer due. Credit note numbers come from the `credit_note`
  number series for the financial year of the return date.
- Returns need the `sales.cancel_or_refund` permission. Reads are open to any
  signed-in user.

## Customers and credit

- A `customer` stores a name, a phone number, a credit limit in paise and an
  active flag. Phone numbers are unique without regard to case. The master
  holds no health data.
- A credit sale uses `customer_id` on the bill and pays less than the bill
  total. The shortfall becomes customer credit. It is rejected when it would
  go above the credit limit or when the customer is not active.
- `customer_ledger` is append-only. Each row stores a signed amount in paise:
  a credit sale adds to the due, a collection or a credit refund reduces it,
  and `balance_after` keeps the running balance. The balance never goes below
  zero.
- Collections are stored in `customer_payment` with the received date, mode,
  reference and note. A collection cannot be more than the customer dues.
- Customer ageing uses buckets of 0 to 30, 31 to 60, 61 to 90 and over 90
  days from the sale date. Collections and credit refunds reduce the oldest
  unpaid invoice first.
- Customer reads are open to any signed-in user. Writes need `sales.bill`.

## Cash shifts

- A `cash_shift` belongs to one counter name (default `Main`). Only one shift
  can be open per counter.
- A shift opens with a float in paise. Expenses and withdrawals are stored in
  `cash_movement` with amount, reason and optional reference. They are only
  allowed while the shift is open.
- The expected cash is the float plus cash sale payments in the shift, minus
  cash refunds, expenses and withdrawals. Only cash mode counts: card, UPI,
  bank, cheque and credit do not move the drawer.
- The expected cash stays hidden while the shift is open. The cashier counts
  the drawer and sends the counted amount to close the shift. The response
  then shows expected cash, counted cash and the difference.
- A difference that is not zero needs a closing note. A closed shift cannot be
  changed or closed again.
- Shift reads are open to any signed-in user. Writes need `sales.bill`.

## Audit log

- Every security action writes an entry to `audit_log` in the same transaction:
  owner setup, user create or change, password reset, unlock, role permission
  change, sign-in, failed sign-in, account lock, session unlock and sign-out.
- Entries are append-only and hash-chained. Each entry stores the previous
  entry hash and its own SHA-256 hash over all fields. Editing or removing an
  entry breaks `/audit/verify`.
- `latest_audit_hash` returns the head hash for the day-close slip.
- Writes use `BEGIN IMMEDIATE` (`app/db/transaction.py`) so two writers wait
  for each other and never fork the chain.

## Alerts and scheduled jobs

- `GET /alerts` lists active products below the low-stock level, batches with
  stock that are expired or expire within 30, 60 or 90 days, and batches with
  stock but no sale in the last 90 or 180 days. It never changes data.
- The scheduler thread runs while the backend is alive. After the startup
  delay it checks database integrity, stock balances against the ledger and the
  audit chain, revokes expired sessions, and writes one backup per day.
- The body of a job pass lives in `app/jobs/service.py`. The API can run one
  pass on demand with `POST /jobs/run`.

## Reports and exports

- Sales, purchase, GST, profit, stock valuation and staff sales reports filter
  by date range. Purchase reports can filter by supplier and sales reports by
  staff member. Profit and stock valuation need the cost and profit
  permission.
- Profit is a management view: revenue excludes tax, cost of goods sold uses
  the batch purchase rate, and cash expenses come from cash shifts.
- Every report exports as CSV, Excel (`.xlsx`) or PDF. The writers are small
  and need no extra packages.

## Backups and restore

- A backup is a standalone SQLCipher file in `<data_dir>/backups/`, encrypted
  with a passphrase of at least 8 characters. The owner can send a passphrase
  or use the app-managed passphrase kept with Windows DPAPI.
- Each backup has a small JSON sidecar with non-personal details: time, app
  version, schema revision, last audit hash, last invoice number and stock
  value. The response shows this manifest after a restore so the owner can
  compare it with the old computer.
- Restore checks the passphrase, integrity and schema revision first. It
  keeps a safety copy (`safety-before-restore-*.mdb`) of the live database,
  writes the restored copy with the app key, and adds an audit entry.
- Before a migration that changes the schema, startup saves a
  `pre-upgrade-*.mdb` copy of the database.
- Configured local and USB backup folders in `backup_targets` receive a copy
  after each manual or scheduled backup.

## Licence and updates

- A desktop creates a random device ID and Ed25519 key pair on first activation.
  The private key is DPAPI-wrapped in the local data folder and never sent to the
  central licensing server.
- Licence certificates use `MDL2`, device certificates use `MDD1`, and update
  packages retain the offline `MDU1` format. The desktop checks both certificate
  signatures and bindings against `MEDISTORE_LICENSING_PUBLIC_KEY_HEX`.
- A fresh install starts a 30-day local trial on bootstrap. Expired terms enter
  offline grace; suspended, revoked or deactivated devices become read-only
  immediately. The app never deletes local shop data.
- Failed network revalidation never blocks startup. A scheduler pass retries at
  the configured 24-hour interval.
- Offline update packages use the prefix `MDU1` and
  `MEDISTORE_UPDATE_PUBLIC_KEY_HEX`. Verification remains separate from
  subscription licensing.

## Hardening and diagnostics

- Every response carries safe headers: no-sniff, frame deny, no referrer,
  same-origin opener policy and a limited permissions policy.
- Requests from an unknown Host name are rejected, so a web page cannot reach
  the local API through DNS rebinding. Bodies above 5 MB are rejected.
- `GET /system/integrity` checks the database, batch balances against the
  ledger and the audit hash chain.
- `GET /system/diagnostics` gives row counts, database size, licence state and
  the latest backup with no customer or patient details.

## Layout

| Path | Purpose |
|---|---|
| `app/main.py` | FastAPI app factory (`create_app`) |
| `app/config.py` | Pydantic settings (`Settings`, `get_settings`) |
| `app/api/` | Routers (`health.py`) |
| `app/common/` | Shared helpers: money in paise, UTC clock, UUIDv7 keys, password hashing, session tokens, request ID |
| `app/domain/` | Business rules: FEFO, GST split, stock ledger, permissions |
| `app/db/` | Engine, key file, declarative base, models (`models.py`), UTC datetime type and migration runner |
| `app/domain/` | Business rules: permissions catalog, auth and sessions, shop settings, catalogue, tax rates, number series |
| `app/jobs/` | Backup, alerts, integrity check |
| `app/audit/` | Hash-chained audit log writer, chain check and actions |
| `migrations/` | Alembic environment and forward-only version scripts |
| `tests/` | pytest tests |
