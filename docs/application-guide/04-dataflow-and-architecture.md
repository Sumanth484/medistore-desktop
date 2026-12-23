# Dataflow, Inputs and Outputs

This file traces one request from the UI to the database and back, lists API
contracts for each module, and documents the background work in the backend.
All routes are mounted in `backend/app/main.py`. There are no webhooks,
message queues, email senders, caches or third-party API calls in the code.

## 1. System dataflow diagram

```mermaid
flowchart LR
    subgraph UI["Desktop window (pywebview) or browser"]
        F["React form / button\n(frontend/src/*.tsx)"]
        ST["Local component state\nuseState / useEffect"]
        SS["sessionStorage\nmedistore.sessionToken\nmedistore.sessionUser"]
        C["API client request()\nfrontend/src/api.ts\nadds Accept, Content-Type, Bearer"]
        F --> ST
        SS --> C
        ST --> C
    end

    subgraph EDGE["Local transport"]
        V["Vite dev proxy /api -> 127.0.0.1:8000\n(dev only)"]
        S["FastAPI StaticFiles\nfrontend/dist (packaged / preview)"]
        C --> V
        C --> S
    end

    subgraph API["FastAPI process (backend/app/main.py)"]
        H["HardeningMiddleware\nHost allow-list, 5 MB body limit,\nsecurity headers"]
        RI["RequestIdMiddleware\nX-Request-ID"]
        RT["Router (backend/app/api/*.py)\nPydantic request parsing"]
        DP["Dependencies (app/api/deps.py)\nDB session, Bearer token,\nauthenticate, require_permission"]
        DM["Domain service (backend/app/domain/*.py)\nvalidation, business rules,\nimmediate_transaction"]
        AU["Audit service (app/audit/service.py)\nappend hash-chained row"]
        ORM["SQLAlchemy 2.0 Session\nORM models (app/db/models.py)"]
        SC["SQLCipher connection\nPRAGMA key, foreign_keys=ON,\nWAL, synchronous=FULL"]
        H --> RI --> RT --> DP --> DM
        DM --> ORM --> SC
        DM --> AU --> ORM
        RT --> ERR["Error handlers (app/api/errors.py)\nDomainError -> HTTP status + detail"]
    end

    V --> H
    SC --> DB[("medistore.db\n%PROGRAMDATA%\\Medistore")]
    DM --> FS["Files:\nbackups/*.mdb + *.json\nlogs/medistore.log\nbackups/external copies"]
    RT --> RESP["JSON response or file\n+ X-Request-ID + security headers"]
    ERR --> RESP
    RESP --> UI
    UI -->|"inline success/error box,\ntable reload, tab switch"| F
```

### Middleware order

`create_app` calls `app.add_middleware(RequestIdMiddleware)` before router
registration and `app.add_middleware(HardeningMiddleware)` at the end
(`backend/app/main.py`). In Starlette, the last added middleware is outermost,
so every HTTP request passes through:

1. `HardeningMiddleware` (`backend/app/api/hardening.py`):
   - Rejects any Host header whose host part is not in
     `{127.0.0.1, localhost, ::1, [::1], testserver}` with HTTP 400
     `{"detail":"Invalid Host header."}`.
   - Rejects a `Content-Length` above 5,000,000 bytes with HTTP 413
     `{"detail":"Request body is too large."}`.
   - Adds response headers if missing: `x-content-type-options: nosniff`,
     `x-frame-options: DENY`, `referrer-policy: no-referrer`,
     `cross-origin-opener-policy: same-origin`,
     `permissions-policy: camera=(), microphone=(), geolocation=()`.
2. `RequestIdMiddleware` (`backend/app/common/request_id.py`): sets
   `request.state.request_id` and returns `X-Request-ID` (32 hex characters).
3. Router and dependencies. `get_db` yields a SQLAlchemy `Session` on
   `request.app.state.engine`. `get_bearer_token` requires
   `Authorization: Bearer <token>`. `authenticate` checks the SHA-256 token
   hash in `user_session`, revocation, expiry, active user and 5-minute idle
   lock, then updates `last_seen_at`.
4. Domain service runs inside `immediate_transaction`
   (`backend/app/db/transaction.py`, `BEGIN IMMEDIATE`). Append-only records
   (`stock_ledger`, `customer_ledger`, `audit_log`) are written in the same
   transaction.
5. Error handlers map `DomainError` subclasses to HTTP status with body
   `{"detail": "<message>"}`. FastAPI/Pydantic validation failures return the
   standard 422 body whose `detail` is an array.

### Startup and shutdown flow

- FastAPI lifespan (`backend/app/main.py`): configure rotating logs, run
  `upgrade_to_head` (pre-upgrade snapshot if schema changes, then Alembic
  `upgrade head`), create the SQLCipher engine (creates/reads DPAPI key and
  restricts folder permissions), seed default roles/permissions, store
  settings and engine on `app.state`, start `JobScheduler` unless
  `jobs_enabled` is false. On shutdown, stop the scheduler and dispose the
  engine.
- Desktop shell (`desktop/main.py`): picks a free port when a built frontend
  exists and no `MEDISTORE_UI_URL` is set, starts the bundled backend exe or
  Uvicorn via the backend venv, redirects backend stdout/stderr to
  `backend-console.log`, sets `MEDISTORE_STARTUP_LOG`, waits up to 60 seconds
  for `GET /health` with a direct `http.client` call, then opens a 1280x800
  pywebview window (minimum 1024x700). On exit it terminates the backend
  process.

### Example sequence: finalise a cash sale

```mermaid
sequenceDiagram
    actor Cashier
    participant UI as Billing.tsx
    participant API as FastAPI /sales/invoices
    participant Billing as domain/billing.py
    participant Stock as domain/stock.py
    participant DB as SQLCipher DB
    participant Audit as audit service

    Cashier->>UI: Click "Save bill"
    UI->>UI: Check cart and payment total
    UI->>API: POST /sales/invoices (Bearer, request_key, lines, payments)
    API->>API: authenticate + require sales.bill
    API->>Billing: create_and_finalise_bill(...)
    Billing->>DB: Check request_key (idempotency)
    Billing->>DB: Load product, pick FEFO batch or validate batch
    Billing->>DB: Validate customer / prescriber / supervisor / discount
    Billing->>DB: take_next_number("sales_invoice")
    Billing->>Stock: record_movement(-qty) for each line
    Stock->>DB: Update batch.qty_on_hand + insert stock_ledger
    Billing->>DB: Insert sale_payment rows, maybe customer_ledger
    Billing->>Audit: append "sale.finalised"
    Audit->>DB: Insert audit_log row with prev_hash and entry_hash
    DB-->>Billing: Commit
    Billing-->>API: SaleInvoice
    API-->>UI: 201 SaleInvoiceOut
    UI-->>Cashier: Clear cart, open Invoices tab
```

## 2. Common request/response headers and error shape

Request headers used by `frontend/src/api.ts`:

| Header | Value | When |
|---|---|---|
| `Accept` | `application/json` (exports use `*/*`) | every JSON request |
| `Content-Type` | `application/json` | when a body is sent |
| `Authorization` | `Bearer <token>` | every authenticated request |

Response conventions:

- JSON bodies for data endpoints; 204 with empty body for some deletes/logout.
- `X-Request-ID` and security headers on every response.
- Error body: `{"detail": "message"}` for domain and HTTP errors. FastAPI
  request validation errors return HTTP 422 with a list in `detail`.
- Export endpoints return bytes with `Content-Disposition: attachment;
  filename="<report>-<YYYYMMDD-HHMMSS>.<csv|xlsx|pdf>"` and media types
  `text/csv; charset=utf-8`,
  `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, or
  `application/pdf`.

## 3. API input/output contract summary

Legend: Auth = any valid bearer token; permissions are listed by code.
Every write endpoint runs in one database transaction and adds audit rows
where noted.

### 3.1 Health, setup, auth

| Method & path | Access | Request | Response | Side effects |
|---|---|---|---|---|
| `GET /health` | Public | none | 200 `{status, app, version, database, schema_revision}`; 503 when DB check fails | Reads `PRAGMA cipher_version` and `alembic_version` |
| `POST /setup/owner` | Public, only on empty `user` table | `{username, full_name, password}` (password >= 8) | 201 `UserOut` | Creates Owner user; audit `user.owner_created` |
| `POST /auth/login` | Public | `{username, password}` | 200 `{token, expires_at, user: UserInfo}` | New `user_session`; resets failures; audit `auth.login` or `auth.login_failed`; locks after 5 failures (audit `auth.account_locked`) |
| `POST /auth/logout` | Bearer token | none | 204 | Revokes session; audit `auth.logout` |
| `GET /auth/me` | Auth | none | 200 `UserInfo` | Updates `last_seen_at`; 423 if idle locked |
| `POST /auth/unlock` | Bearer token | `{password}` | 200 `UserInfo` | Updates `last_seen_at`; audit `auth.session_unlocked`; 401 wrong password |
| `POST /auth/change-password` | Bearer token | `{current_password, new_password}` (new password >= 8) | 200 `UserInfo` | Verifies the current password; updates the hash; clears `must_change_password`; resets failed-login count and lock; revokes all other sessions; audit `user.password_changed`. Current session stays active |
`UserInfo`: `{id, username, full_name, role, permissions[], must_change_password}`.
`UserOut`: adds `is_active, failed_login_count, locked_until, last_login_at,
created_at`.

### 3.2 Users, roles, audit

| Method & path | Access | Request | Response | Side effects |
|---|---|---|---|---|
| `GET /users` | Admin | none | 200 `UserOut[]` | — |
| `POST /users` | Admin | `{username, full_name, password, role, must_change_password}` | 201 `UserOut` | Argon2 hash; audit `user.created` |
| `PATCH /users/{user_id}` | Admin | any of `{full_name, role, is_active}` | 200 `UserOut` | Audit `user.updated`; disabling revokes sessions; blocks removing last active Owner |
| `POST /users/{user_id}/reset-password` | Admin | `{new_password}` >= 8 | 200 `UserOut` | New hash, `must_change_password=true`, clears lock, revokes sessions; audit `user.password_reset` |
| `POST /users/{user_id}/unlock` | Admin | none | 200 `UserOut` | Clears failures and lock; audit `user.unlocked` |
| `GET /roles` | Admin | none | 200 `RoleOut[]` `{id, name, description, is_system, permissions[]}` | — |
| `PUT /roles/{role_id}/permissions` | Admin | `{permissions: string[]}` | 200 `RoleOut` | Replaces role permissions; audit `role.permissions_updated`; Owner must keep admin permission |
| `GET /audit?limit=` | Admin | `limit` 1 to 200, default 50 | 200 `AuditEntryOut[]` newest first | — |
| `GET /audit/verify` | Admin | none | 200 `{valid, entries, broken_at_seq, head_hash}` | Full chain hash check |

### 3.3 Settings

| Method & path | Access | Request | Response | Side effects |
|---|---|---|---|---|
| `GET /settings` | Auth | none | 200 all six groups with defaults | — |
| `GET /settings/{group}` | Auth | `group` in `shop_profile, gst, drug_licences, invoice_layout, printers, backup_targets` | 200 group JSON | Unknown group -> 422 |
| `PUT /settings/{group}` | Admin | Full group JSON (extra fields forbidden) | 200 saved group | Upserts `setting` row; audit `setting.updated` with changed field names |

### 3.4 Catalogue, tax rates, number series

| Method & path | Access | Request | Response | Side effects |
|---|---|---|---|---|
| `GET /catalogue/manufacturers?include_inactive=` | Auth | — | 200 `ManufacturerOut[]` | — |
| `POST /catalogue/manufacturers` | Catalogue | `{name}` | 201 | Audit `manufacturer.created` |
| `PATCH /catalogue/manufacturers/{id}` | Catalogue | `{name?, is_active?}` | 200 | Audit `manufacturer.updated` |
| `GET /catalogue/salts?include_inactive=` | Auth | — | 200 `SaltOut[]` | — |
| `POST /catalogue/salts` | Catalogue | `{name}` | 201 | Audit `salt.created` |
| `PATCH /catalogue/salts/{id}` | Catalogue | `{name?, is_active?}` | 200 | Audit `salt.updated` |
| `GET /catalogue/products/duplicate-check?name=` | Auth | `name` 1 to 200 | 200 similar active products | — |
| `GET /catalogue/products?search=&include_inactive=` | Auth | — | 200 `ProductOut[]` with `salts[]`, `pack_units[]` | — |
| `POST /catalogue/products` | Catalogue | `{name, product_type, manufacturer_id, base_unit, hsn_code, schedule, gst_rate_basis_points, salts[{salt_id, strength}], pack_units[{name, factor, barcode}]}` | 201 `ProductOut` | Validates product rules and active tax rate; inserts product, composition, packs; audit `product.created` |
| `GET /catalogue/products/{id}` | Auth | — | 200 `ProductOut` | — |
| `PATCH /catalogue/products/{id}` | Catalogue | partial fields; `salts` replaces composition; nullable `manufacturer_id` | 200 `ProductOut` | Audit `product.updated`; requires active tax rate when GST rate changes |
| `POST /catalogue/products/{id}/pack-units` | Catalogue | `{name, factor, barcode}` | 201 `PackUnitOut` | Audit `pack_unit.created` |
| `PATCH /catalogue/pack-units/{id}` | Catalogue | `{name?, factor?, barcode?}` | 200 | Audit `pack_unit.updated` |
| `DELETE /catalogue/pack-units/{id}` | Catalogue | none | 204 | Hard delete; audit `pack_unit.deleted` |
| `GET /catalogue/barcode/{barcode}` | Auth | path barcode | 200 `{product, pack_unit}` | 404 "No product found for this barcode." |
| `GET /catalogue/tax-rates` | Auth | — | 200 `TaxRateOut[]` | — |
| `POST /catalogue/tax-rates` | Admin | `{name, rate_basis_points, effective_from, effective_to?}` | 201 | Audit `tax_rate.created`; rejects overlap per rate |
| `PATCH /catalogue/tax-rates/{id}` | Admin | `{name?, effective_to?}` | 200 | Audit `tax_rate.updated`; rate value/start fixed |
| `GET /catalogue/number-series?doc_type=` | Auth | — | 200 `NumberSeriesOut[]` | — |
| `POST /catalogue/number-series` | Admin | `{doc_type, financial_year?, prefix?, next_number?, width?}` | 201 | Audit `number_series.created`; unique per doc type + FY |
| `PATCH /catalogue/number-series/{id}` | Admin | `{prefix?, width?, next_number?}` | 200 | Audit `number_series.updated`; next number forward only |

### 3.5 Stock, batches, counts, recall

| Method & path | Access | Request | Response | Side effects |
|---|---|---|---|---|
| `GET /stock/batches?product_id=&search=&in_stock_only=&rack=` | Auth | — | 200 `BatchOut[]` | — |
| `POST /stock/batches` | Catalogue; Adjust if opening qty > 0 | `{product_id, batch_no, expiry_date, mrp_paise, purchase_rate_paise?, opening_qty_base?, rack?}` | 201 `BatchOut` | Creates batch; optional `opening` ledger row; audit `batch.created` |
| `GET /stock/batches/{id}` | Auth | — | 200 `BatchOut` | — |
| `PATCH /stock/batches/{id}` | Catalogue | `{mrp_paise?, purchase_rate_paise?, rack?}` | 200 `BatchOut` | Audit `batch.updated` |
| `POST /stock/batches/{id}/quarantine` | Adjust | `{reason}` | 200 `BatchOut` | Sets quarantine flags; audit `batch.quarantined` |
| `POST /stock/batches/{id}/release` | Adjust | `{note?}` | 200 `BatchOut` | Clears quarantine flags; audit `batch.released` |
| `GET /stock/ledger?product_id=&batch_id=&limit=` | Auth | `limit` 1 to 500, default 100 | 200 `LedgerOut[]` | — |
| `POST /stock/adjustments` | Adjust; Owner if value > 50,000 paise | `{batch_id, quantity_delta, reason, reason_code}` | 201 `LedgerOut` | `stock_ledger` row `adjustment_in`/`adjustment_out`; audit `stock.adjusted` |
| `GET /stock/counts?status=` | Auth | — | 200 `StockCountOut[]` | — |
| `POST /stock/counts` | Catalogue | `{rack, note?}` | 201 `StockCountOut` | Snapshots batches on rack into lines; audit `stock_count.created` |
| `GET /stock/counts/{id}` | Auth | — | 200 | — |
| `PUT /stock/counts/{id}/counts` | Catalogue | `{lines:[{line_id, counted_qty_base}]}` | 200 | Draft only; sets counted/difference; audit `stock_count.counted` |
| `POST /stock/counts/{id}/review` | Catalogue | none | 200 | Draft only, all lines counted; status `reviewed`; audit `stock_count.reviewed` |
| `POST /stock/counts/{id}/reconcile` | Adjust; Owner if value > 50,000 paise | none | 200 | Posts adjustments per difference; status `reconciled`; audit `stock_count.reconciled` |
| `GET /stock/recall?batch_no=` | Auth | `batch_no` 1 to 40 | 200 `{query, batches[], purchases[], sales[]}` | — |

### 3.6 Suppliers and purchases

| Method & path | Access | Request | Response | Side effects |
|---|---|---|---|---|
| `GET /suppliers?search=&include_inactive=` | Auth | — | 200 `SupplierOut[]` with `balance_paise` | — |
| `POST /suppliers` | Purchase | `{name, phone?, gstin?, address?}` | 201 `SupplierOut` | Audit `supplier.created` |
| `GET /suppliers/{id}` | Auth | — | 200 `SupplierOut` | — |
| `PATCH /suppliers/{id}` | Purchase | partial fields; null clears optional fields | 200 `SupplierOut` | Audit `supplier.updated` |
| `GET /suppliers/{id}/payments` | Auth | — | 200 `SupplierPaymentOut[]` | — |
| `POST /suppliers/{id}/payments` | Purchase | `{amount_paise, paid_on, mode, reference?, note?}` | 201 `SupplierPaymentOut` | Rejects overpayment; audit `supplier_payment.recorded` |
| `GET /purchases/invoices?supplier_id=&from_date=&to_date=` | Auth | — | 200 `PurchaseInvoiceOut[]` with lines | — |
| `POST /purchases/invoices` | Purchase | `{supplier_id, supplier_invoice_no, invoice_date, lines[{product_id, batch_no, expiry_date, mrp_paise, quantity_base, free_qty_base?, purchase_rate_paise, gst_rate_basis_points}]}` | 201 `PurchaseInvoiceOut` | Creates/updates batch and cost; `purchase` ledger rows for qty + free; invoice number from `purchase_invoice` series; audit `purchase.posted` |
| `GET /purchases/invoices/{id}` | Auth | — | 200 invoice with lines | — |
| `GET /purchases/returns?supplier_id=` | Auth | — | 200 `PurchaseReturnOut[]` | — |
| `POST /purchases/returns` | Purchase | `{invoice_id, return_date, reason, lines[{invoice_line_id, quantity_base}]}` | 201 `PurchaseReturnOut` | `purchase_return` ledger rows; debit note number; audit `purchase_return.posted` |
| `GET /purchases/dues?as_of=` | Auth | — | 200 `SupplierAgeingOut[]` | — |

### 3.7 Sales, held bills, returns

| Method & path | Access | Request | Response | Side effects |
|---|---|---|---|---|
| `POST /sales/invoices` | Bill | `{request_key, sale_date?, customer_id?, customer_name?, customer_phone?, customer_state?, prescriber_name?, prescriber_reg_no?, prescription_ref?, lines[{product_id, batch_id?, quantity_base, unit_price_paise, discount_paise?, batch_override_reason?}], payments[{mode, amount_paise, reference?}], supervisor_username?, supervisor_password?}` | 201 `SaleInvoiceOut` (also returned for an existing `request_key`) | Finalises: stock `sale` movements, payments, optional credit ledger, invoice number; audit `sale.finalised` |
| `GET /sales/invoices?from_date=&to_date=` | Auth | — | 200 finalised `SaleInvoiceOut[]` with lines and payments | — |
| `GET /sales/invoices/{id}` | Auth | — | 200 `SaleInvoiceOut` | — |
| `POST /sales/held-bills` | Bill | draft fields + `request_key` (no payments/supervisor) | 201 held `SaleInvoiceOut` | Audit `sale.held`; no stock movement |
| `GET /sales/held-bills` | Auth | — | 200 held bills | — |
| `PUT /sales/held-bills/{id}` | Bill | same as held bill | 200 updated held bill | Replaces lines; audit `sale.held_updated`; held only |
| `DELETE /sales/held-bills/{id}` | Bill | none | 204 | Deletes held bill (cascade lines/payments); audit `sale.held_discarded`; finalised rejected 422 |
| `POST /sales/held-bills/{id}/finalise` | Bill | `{payments[], supervisor_username?, supervisor_password?}` | 200 finalised `SaleInvoiceOut` | Same finalisation side effects as direct sale |
| `GET /sales/h1-register?from_date=&to_date=` | Auth | — | 200 `H1RegisterRowOut[]` | Rows are finalised lines with schedule `H1` |
| `POST /sales/returns` | Refund | `{request_key, invoice_id, return_date?, reason, refund_mode, refund_reference?, lines[{invoice_line_id, quantity_base, restock?}]}` | 201 `SaleReturnOut` | Credit note number; optional `sale_return` stock restock; optional credit ledger reduction; audit `sale.returned` |
| `GET /sales/returns?invoice_id=&from_date=&to_date=` | Auth | — | 200 `SaleReturnOut[]` with lines | — |
| `GET /sales/returns/{id}` | Auth | — | 200 `SaleReturnOut` | — |

### 3.8 Customers and cash shifts

| Method & path | Access | Request | Response | Side effects |
|---|---|---|---|---|
| `GET /customers?search=&include_inactive=` | Auth | — | 200 `CustomerOut[]` with balance and available credit | — |
| `POST /customers` | Bill | `{name, phone, credit_limit_paise?}` | 201 `CustomerOut` | Audit `customer.created`; duplicate phone rejected |
| `GET /customers/ageing?as_of=` | Auth | — | 200 `CustomerAgeingOut[]` | — |
| `GET /customers/{id}` | Auth | — | 200 `CustomerOut` | — |
| `PATCH /customers/{id}` | Bill | `{name?, phone?, credit_limit_paise?, is_active?}` | 200 `CustomerOut` | Audit `customer.updated` |
| `GET /customers/{id}/ledger?limit=` | Auth | `limit` 1 to 500, default 100 | 200 `CustomerLedgerOut[]` | — |
| `GET /customers/{id}/payments` | Auth | — | 200 `CustomerPaymentOut[]` | — |
| `POST /customers/{id}/payments` | Bill | `{amount_paise, received_on, mode, reference?, note?}` | 201 `CustomerPaymentOut` | Rejects overpayment; inserts `customer_payment` and negative `customer_ledger`; audit `customer_payment.recorded` |
| `GET /cash-shifts?status=` | Auth | — | 200 `CashShiftOut[]` with totals; expected hidden while open | — |
| `POST /cash-shifts` | Bill | `{counter_name?, opening_float_paise?}` | 201 `CashShiftOut` | Blocks second open shift on same counter; audit `cash_shift.opened` |
| `GET /cash-shifts/current?counter_name=` | Auth | default `Main` | 200 `CashShiftOut`; 404 when none open | — |
| `GET /cash-shifts/{id}` | Auth | — | 200 `CashShiftOut` | — |
| `POST /cash-shifts/{id}/close` | Bill | `{counted_cash_paise, closing_note?}` | 200 `CashShiftOut` | Computes expected and difference; requires note on difference; audit `cash_shift.closed` |
| `GET /cash-shifts/{id}/movements` | Auth | — | 200 `CashMovementOut[]` | — |
| `POST /cash-shifts/{id}/movements` | Bill | `{movement_type, amount_paise, reason, reference?, happened_at?}` | 201 `CashMovementOut` | Open shifts only; audit `cash_movement.recorded` |

### 3.9 Alerts, reports, exports

| Method & path | Access | Request | Response | Side effects |
|---|---|---|---|---|
| `GET /alerts?as_of=` | Auth | date | 200 `AlertsOut` with low_stock, expired, expiring_30/60/90, non_moving | Read-only |
| `GET /reports/sales-summary?from_date=&to_date=&user_id=` | Auth | — | 200 `SalesSummaryOut` | Read-only |
| `GET /reports/purchases-summary?from_date=&to_date=&supplier_id=` | Auth | — | 200 `PurchaseSummaryOut` | Read-only |
| `GET /reports/gst-summary?from_date=&to_date=` | Auth | — | 200 `GstSummaryOut` with output_rows, input_rows, net tax | Read-only |
| `GET /reports/profit?from_date=&to_date=` | Cost | — | 200 `ProfitSummaryOut` | Read-only |
| `GET /reports/stock-valuation?as_of=` | Cost | — | 200 `StockValuationOut` | Read-only |
| `GET /reports/staff-sales?from_date=&to_date=` | Auth | — | 200 `StaffSalesRowOut[]` | Read-only |
| `GET /reports/{report_name}/export?format=csv|xlsx|pdf&...filters` | Auth; Cost for profit/stock-valuation | `report_name` in `sales-summary, purchases-summary, gst-summary, profit, stock-valuation, staff-sales` | 200 file bytes | Read-only; file generated in memory |

### 3.10 Backups, licence, updates, system, jobs

| Method & path | Access | Request | Response | Side effects |
|---|---|---|---|---|
| `GET /backups` | Admin | — | 200 `BackupOut[]` from sidecars | — |
| `POST /backups` | Admin | `{passphrase?}` | 201 `BackupOut` | Writes encrypted `.mdb` and `.json` sidecar in `<data_dir>/backups/`, copies to configured local/USB folders, prunes above 30, audit `backup.created` |
| `GET /backups/passphrase` | Admin | none | 200 `{passphrase}` (app-managed, DPAPI-wrapped in `backup.key`) | — |
| `POST /backups/verify` | Admin | `{passphrase, file_name?|path?}` | 200 `{file_name, schema_revision}` | Checks passphrase, SQLCipher integrity, schema revision |
| `POST /backups/restore` | Admin | `{passphrase, file_name?|path?}` | 200 `{file_name, schema_revision, safety_copy, message}` | Verifies; closes/disposes engine; copies live DB to safety file; replaces DB with restored copy re-encrypted with app key; audit `backup.restored` (written to restored DB) |
| `DELETE /backups/{file_name}` | Admin | name matching `^medistore-\d{8}-\d{6}(?:-\d+)?\.mdb$` | 204 | Removes backup and sidecar; audit `backup.deleted` |
| `GET /licence` | Auth | — | 200 `LicenceOut` | May create `licence_trial_started` setting on first call |
| `POST /licence/activate` | Admin | `{licence_key}` | 200 `LicenceOut` | Stores signed token in `setting` key `licence`; audit `licence.activated` |
| `POST /updates/verify` | Admin | `{package}` | 200 `UpdateOut` | Verifies Ed25519 signature; audit `update.verified`; does not install |
| `GET /system/integrity` | Admin | none | 200 `IntegrityOut` (`database_ok`, `stock_ok`, `mismatched_batches`, `audit_ok`, counts, head hash) | Runs `PRAGMA integrity_check` and ledger comparison |
| `GET /system/diagnostics` | Admin | none | 200 `DiagnosticsOut` | Row counts, DB size, licence, latest backup |
| `POST /jobs/run` | Admin | `{run_backup: bool}` | 200 `JobRunOut` `{ran_at, integrity_ok, sessions_revoked, backup}` | Runs one scheduler pass immediately; may write a `scheduled` backup |

## 4. Async and background processes

There are no cron jobs, queues, webhooks, email senders, caches or websocket
handlers. The only background execution is inside the backend process.

| Process | Trigger | Code | Behaviour |
|---|---|---|---|
| Job scheduler thread | Backend start when `jobs_enabled` is true (default) | `backend/app/jobs/scheduler.py` | Daemon thread `medistore-jobs`. Waits `jobs_startup_delay_seconds` (default 15) then runs a pass immediately, then every `jobs_interval_minutes` (default 60) |
| Job pass | Scheduler tick, or manual `POST /jobs/run` | `backend/app/jobs/service.py:run_scheduled_jobs` | Checks DB integrity, compares every `batch.qty_on_hand` with the sum of `stock_ledger.quantity_delta`, verifies the audit hash chain, revokes expired sessions (`expires_at < now`, `revoked_at` null). Logs a warning if integrity fails. Errors in a pass are logged and never stop the backend |
| Daily backup | At most one per UTC date during a scheduled pass | `JobScheduler.tick` -> `create_system_backup` | Writes a backup labelled `scheduled` using the app-managed passphrase. The date check is in memory (`_last_backup_date`), so a backend restart can write one extra scheduled backup on the next tick |
| Manual job pass | `POST /jobs/run` | `backend/app/api/system.py` | Same as a tick; `run_backup` controls whether a backup is written |
| Frontend idle timer | User activity events `mousemove`, `mousedown`, `keydown`, `touchstart` | `frontend/src/App.tsx` | Locks the screen after 5 idle minutes; backend enforces the same idle lock through `session_idle_minutes` |
| Desktop health wait | Window start | `desktop/main.py` | Polls `GET /health` every 0.2 s for up to 60 s; fails with log tails when backend exits or times out |
| Alembic pre-upgrade snapshot | Backend start if schema revision differs from head | `backend/app/db/migrate.py` | Writes `backups/pre-upgrade-<revision>.mdb` before upgrading |

Not present in code: payment webhooks, subscription renewal jobs, email or
SMS sending, external HTTP clients in the backend, file upload endpoints,
websocket/SSE channels.
