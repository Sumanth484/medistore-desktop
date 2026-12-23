# Medistore Application Guide — Index

This guide describes the Medistore code in this repository as it exists today.
Every statement is based on source files. Where the code is partial or unclear,
the text marks it with `[TODO / UNCLEAR IN CODE]`.

## 1. What the application is

Medistore is a local-first Windows desktop application for one medical shop
counter. It runs on one computer, uses one encrypted SQLite database, and makes
no outbound network calls. The backend is a FastAPI process that listens on
`127.0.0.1`. A pywebview window starts the backend, waits for `/health`, and
loads the built React screen from the same local origin.

Core areas in the code:

- Counter sales (bills, held bills, split payments, GST, Schedule H/H1/X rules,
  FEFO batch selection, credit sales).
- Purchases (suppliers, inward invoices, batches, supplier payments, returns,
  dues and ageing).
- Stock control (batches, append-only stock ledger, adjustments, quarantine,
  rack counts, batch recall).
- Customers and credit (credit limit, append-only credit ledger, collections,
  ageing).
- Cash shifts (opening float, expense/withdrawal movements, counted close).
- Reports and exports (sales, purchases, GST, profit, stock valuation, staff
  sales; CSV, XLSX, PDF).
- Administration (users, roles and permissions, hash-chained audit log, shop
  settings, GST rates, number series).
- Backups, offline licence and trial status, update package verification,
  integrity checks and diagnostics.

Source: `README.md`, `backend/app/main.py`, `desktop/main.py`.

## 2. Users, roles and permissions

The system has one shop (no multi-tenant model) and local user accounts.
Five system roles are seeded on every backend start in
`backend/app/domain/permissions.py`. Passwords use Argon2id. A login returns a
random bearer token; only its SHA-256 hash is stored in `user_session`.

| Permission code | Meaning | Owner | Manager | Pharmacist | Cashier | Inventory |
|---|---|---|---|---|---|---|
| `sales.bill` | Create bills, customers, cash shifts | yes | yes | yes | yes | no |
| `sales.sell_scheduled` | Bill Schedule H, H1, X drugs | yes | yes | yes | yes | no |
| `sales.discount_above_limit` | Remove the role discount limit | yes | yes | no | no | no |
| `sales.cancel_or_refund` | Post sale returns and credit notes | yes | yes | yes | no | no |
| `purchases.post` | Suppliers, purchase invoices, payments, returns | yes | yes | no | no | yes |
| `stock.adjust` | Stock adjustments, opening stock, quarantine, count reconcile | yes | yes | no | no | no |
| `reports.view_cost_and_profit` | Profit and stock valuation reports | yes | yes | no | no | no |
| `catalogue.manage` | Manufacturers, salts, products, packs, batches, counts | yes | yes | yes | no | yes |
| `admin.users_licence_restore` | Users, roles, audit, settings, rates, licence, backups, system | yes | no | no | no | no |

Additional role rules:

- Discount limit for a bill: an account with `sales.discount_above_limit` has
  no limit. Otherwise `Pharmacist` gets 20% (2000 basis points), `Cashier`
  gets 10% (1000), and any other role gets 10%.
  Source: `backend/app/domain/billing.py` (`DISCOUNT_LIMITS_BASIS_POINTS`,
  `discount_limit_basis_points`).
- A stock adjustment or stock-count difference above 50,000 paise (₹500) needs
  the `admin.users_licence_restore` permission (Owner).
  Source: `backend/app/api/stock.py` (`_check_adjustment_approval`).
- The Owner role must keep `admin.users_licence_restore`; at least one active
  Owner must always exist. Source: `backend/app/domain/auth.py`.
- There is no API to create a new role. The `role.is_system` flag exists and
  the Admin screen labels non-system roles as "Custom role", but no route
  creates roles. `[TODO / UNCLEAR IN CODE]`

## 3. Tech stack

| Layer | Technology | Location |
|---|---|---|
| Desktop shell | Python 3.12, pywebview 6.2.1, WebView2 | `desktop/main.py`, `desktop/pyproject.toml` |
| Backend API | Python 3.12, FastAPI 0.168.3, Uvicorn 0.58.0, Pydantic 2.14.4, pydantic-settings 2.16.4 | `backend/app/` |
| ORM / migrations | SQLAlchemy 2.0.59 (sync), Alembic 1.20.1, forward-only migrations | `backend/app/db/`, `backend/migrations/` |
| Database | SQLCipher through `sqlcipher3` 0.6.5; WAL, `synchronous=FULL`, foreign keys on | `backend/app/db/engine.py` |
| Key storage | Random 32-byte database key wrapped with Windows DPAPI (current user) in `db.key` | `backend/app/db/keys.py` |
| Passwords / sessions | argon2-cffi 25.1.0; opaque bearer tokens hashed with SHA-256 | `backend/app/common/security.py`, `app/domain/auth.py` |
| Signatures | cryptography (Ed25519) for offline licence (`MDS1`) and update (`MDU1`) tokens | `backend/app/domain/licence.py`, `updates.py`, `tools/licence_tool.py` |
| Background worker | One daemon thread (`JobScheduler`) in the backend process | `backend/app/jobs/scheduler.py`, `service.py` |
| Frontend | React 19.3.1, TypeScript 7.1.2, Tailwind CSS 4.3.5, Vite 8.4.4 | `frontend/src/` |
| State / routing | Local `useState`/`useEffect` only; session in `sessionStorage`; no URL router, no global store | `frontend/src/App.tsx` |
| Payments | No external gateway. Cash/UPI/card/bank/cheque/other are recorded locally in the database | `backend/app/domain/billing.py` |
| Subscriptions | None. Offline trial + signed licence only, and it never blocks data | `backend/app/domain/licence.py` |
| Packaging | PyInstaller 6.14.2 (onedir backend and desktop), Inno Setup script | `packaging/build.ps1`, `packaging/medistore.iss` |

## 4. Architecture at a glance

```mermaid
flowchart LR
    U["Shop user"] --> W["pywebview window\n(desktop/main.py)"]
    W --> B["React UI\n(frontend/dist)"]
    B -->|"fetch JSON + Bearer token"| A["FastAPI on 127.0.0.1\n(backend/app/main.py)"]
    A --> M1["HardeningMiddleware\nHost check, 5 MB limit, headers"]
    M1 --> M2["RequestIdMiddleware\nX-Request-ID"]
    M2 --> R["Routers (backend/app/api)"]
    R --> D["Domain services (backend/app/domain)"]
    D --> DB["SQLCipher SQLite\n%PROGRAMDATA%\\Medistore\\medistore.db"]
    D --> AU["audit_log\nhash chain"]
    D --> FS["Backups, logs"]
    B -.-> T["JobScheduler thread\nintegrity, session cleanup, daily backup"]
    T --> DB
```

- The desktop shell starts the backend on a free localhost port in packaged
  mode, or on port 8000 when it uses the Vite dev server.
  Source: `desktop/main.py`.
- In development, Vite proxies `/api` to `http://127.0.0.1:8000`.
  Source: `frontend/vite.config.ts`, `frontend/src/api.ts`.
- The backend serves `frontend/dist` as static files at `/` when
  `frontend_dist_dir/index.html` exists. Source: `backend/app/main.py`.
- Only the backend touches the database. Source: `README.md`.

## 5. Repository map

| Path | Purpose |
|---|---|
| `backend/app/main.py` | FastAPI app factory, router registration, lifespan (migrations, engine, role seeding, scheduler) |
| `backend/app/config.py` | Pydantic settings, `MEDISTORE_` env prefix, data folder defaults |
| `backend/app/api/` | Route handlers, Pydantic request/response schemas, auth dependency, error mapping, hardening |
| `backend/app/domain/` | Business rules per module (billing, purchases, stock, returns, customers, credit, cash, backups, licence, updates, reports, alerts, ...) |
| `backend/app/db/` | ORM models (`models.py`), engine, DPAPI keys, migrations runner, folder permission hardening, snapshot helpers |
| `backend/app/audit/service.py` | Append-only hash-chained audit log |
| `backend/app/jobs/` | Background scheduler and job pass (integrity, session cleanup, backup) |
| `backend/app/common/` | Clock, UUIDv7, money formatting, request ID, security helpers, signed JSON |
| `backend/migrations/versions/` | 12 forward-only Alembic migrations (`0001_initial` to `0012_inventory_control`) |
| `backend/scripts/seed_sample_data.py` | Sample data seeder that runs through the real API (in-process TestClient) |
| `backend/tests/` | pytest + Hypothesis tests, including API and domain tests |
| `backend/package_backend.py` | PyInstaller entry for the backend executable |
| `desktop/main.py` | pywebview shell, backend launch, health probe, log capture |
| `frontend/src/` | React screens (`App.tsx`, `Billing.tsx`, ...), cookie-cutter-free Tailwind styles, `api.ts` client |
| `packaging/` | `build.ps1` (frontend + PyInstaller + Inno Setup) and `medistore.iss` |
| `tools/licence_tool.py` | CLI to generate Ed25519 keys, signed licences and update packages |
| `docs/application-guide/` | This guide |

## 6. Guide navigation

| File | Contents |
|---|---|
| [00-INDEX.md](./00-INDEX.md) | Overview, roles, tech stack, repository map (this file) |
| [01-pages-and-user-guide.md](./01-pages-and-user-guide.md) | Every screen and tab, access rules, field tables, buttons and API calls |
| [02-data-model-and-dependencies.md](./02-data-model-and-dependencies.md) | ER diagram, independent and dependent objects, delete behavior, creation order |
| [03-manual-qa-testing-playbook.md](./03-manual-qa-testing-playbook.md) | Clean-database bootstrap, happy-path API/UI tests, negative tests |
| [04-dataflow-and-architecture.md](./04-dataflow-and-architecture.md) | Dataflow diagram, API contracts, error mapping, background jobs |
| [05-subscriptions-and-entitlements.md](./05-subscriptions-and-entitlements.md) | Trial and licence logic, role entitlements, enforcement points, local testing |
| [06-database-and-local-queries.md](./06-database-and-local-queries.md) | Local DB connection, read-only diagnostic SQL, reset/seed/migration commands |

## 7. Main gaps found in code

These items are repeated in the relevant files and marked
`[TODO / UNCLEAR IN CODE]` there:

1. No subscription billing, payment gateway, plan tiers or webhooks exist.
   Only a non-blocking offline trial/licence status exists.
2. Licence `features` are parsed and displayed but never enforced.
3. The frontend has no URL routes; all screens are state switches in
   `App.tsx`. Deep links and browser back/forward are not supported.
4. `must_change_password` is stored and returned. `POST /auth/change-password`
   now lets a signed-in user change their own password; the header has a
   "Change password" form for every user.
5. (Fixed) The Billing UI no longer sends a `credit` payment row; unpaid
   total is treated as credit and requires a customer.
6. (Fixed) The Catalogue adjustment form now uses backend reason codes.
7. (Fixed) The Inventory "Review" button is enabled for `draft` counts.
8. (Fixed) The Rates screen now uses `sales_invoice`, `purchase_invoice`,
   `credit_note` and `debit_note`.
9. `sale_invoice.customer_id` is a plain UUID column without a foreign-key
   constraint.
10. The `app_meta` table is created by migration `0001_initial` but no ORM
    model or code uses it.
11. Frontend error handling shows "Request failed" for FastAPI 422 validation
    errors because it only reads string `detail` values.
12. No invoice printing, PDF invoice generation, barcode scan input in Billing,
    or discount input in Billing UI exist yet, although related data fields and
    barcode lookup API exist.
