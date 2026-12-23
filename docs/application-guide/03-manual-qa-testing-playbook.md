# Manual QA Testing Playbook

This playbook tests the app from a clean database using the real API and the
UI. It follows the creation order in
[02-data-model-and-dependencies.md](./02-data-model-and-dependencies.md).
All commands are verified against code paths; examples use `curl` from Git
Bash or any shell with `curl`.

## 1. Prerequisites

From `README.md` and `backend/README.md`:

- Windows 10 22H2 / 11, Python 3.12, `uv`, Node.js 22.12 or later, npm.
- Edge WebView2 Runtime for the desktop shell.
- First-time dependency setup:

```bash
cd backend && uv sync
cd ../desktop && uv sync
cd ../frontend && npm ci
```

Backend checks (run from `backend/`):

```bash
uv run --frozen ruff check .
uv run --frozen mypy app tests
uv run --frozen pytest -q
```

Frontend checks (run from `frontend/`):

```bash
npm run typecheck
npm run build
```

## 2. Clean test environment and bootstrap

Do not point tests at the real shop database. Use a temporary data folder so
the backend creates a new encrypted database and DPAPI key file.

PowerShell (backend terminal):

```powershell
$env:MEDISTORE_DATA_DIR = "$env:TEMP\medistore-qa"
$env:MEDISTORE_JOBS_ENABLED = "false"
cd backend
uv run --frozen uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Git Bash equivalent:

```bash
export MEDISTORE_DATA_DIR="$HOME/medistore-qa"
export MEDISTORE_JOBS_ENABLED=false
cd backend
uv run --frozen uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Startup runs Alembic migrations and seeds permissions and the five default
roles (`app/main.py`, `domain/permissions.py`). Delete the temporary folder
before a test run if it already exists (see
[06-database-and-local-queries.md](./06-database-and-local-queries.md)).

Health check:

```bash
curl -i http://127.0.0.1:8000/health
```

Expected: HTTP 200 with JSON like
`{"status":"ok","app":"Medistore","version":"0.1.0","database":"ok","schema_revision":"0012_inventory_control"}`.
Interactive API docs: http://127.0.0.1:8000/docs.

For UI tests, start the frontend in another terminal:

```bash
cd frontend
npm run dev
```

Open http://127.0.0.1:5173.

### 2.1 Create the first admin (Owner)

UI: open the app, click "First-time setup", enter full name, username,
password (8+ chars), click "Create owner account". Expected: message "Owner
account created. Sign in to continue."

API:

```bash
BASE=http://127.0.0.1:8000
curl -i -X POST $BASE/setup/owner \
  -H "Content-Type: application/json" \
  -d '{"username":"owner","full_name":"Shop Owner","password":"Owner@12345"}'
```

Expected: HTTP 201 with `id`, `username`, `role: "Owner"`, `is_active: true`.

Repeat the call: expected HTTP 409 `{"detail":"An owner account already exists."}`.

Sign in and keep the token:

```bash
curl -i -X POST $BASE/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"owner","password":"Owner@12345"}'
```

Expected: HTTP 200 with `token`, `expires_at`, `user` (role Owner, 9
permissions). Set for later calls:

```bash
TOKEN="paste-token-here"
AUTH="Authorization: Bearer $TOKEN"
```

Any endpoint called without the header returns 401 "Sign in required.".

Sample data shortcut: the repository also has
`backend/scripts/seed_sample_data.py`, which adds staff and sample records
through this same API using a temporary Owner session. Run it from `backend/`:
`uv run --frozen python scripts/seed_sample_data.py`. It needs no Owner
password, is safe to repeat, and prints staff passwords
`Sample@1234` for `priya` (Manager), `arjun` (Pharmacist), `neha` (Cashier)
and `vikram` (Inventory). It stops adding only the records that are missing.

---

## 3. Happy-path end-to-end tests

Each step lists inputs, the endpoint, expected output, and what to verify.
Use the Owner token unless a step is a role test. IDs differ per run; copy
them from the responses.

### Step 1 — Shop settings

```bash
curl -i -X PUT $BASE/settings/shop_profile -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"shop_name":"Sri Sai Medical Store","address_line1":"12 Main Road","address_line2":"","city":"Hyderabad","state":"Telangana","pincode":"500001","phone":"04023456789","email":"shop@example.com"}'
```

Expected: 200 with the saved group. UI alternative: Users -> ... header
"Settings" -> Shop profile -> enter fields -> "Save settings".

Verify DB state: `GET /settings` includes the saved values; audit shows
`setting.updated`.

### Step 2 — GST tax rate (needed before product creation)

```bash
curl -i -X POST $BASE/catalogue/tax-rates -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"name":"GST 5%","rate_basis_points":500,"effective_from":"2020-01-01","effective_to":null}'
```

Expected: 201 with `id`, `rate_basis_points: 500`. Gateway check: duplicate
overlapping period for rate 500 returns 422 "This GST rate already has an
overlapping period.".

UI alternative: header "Rates" -> GST rates -> Name `GST 5%`, Rate % `5`,
Effective from `2020-01-01` -> "Add rate".

### Step 3 — Manufacturer and salt

```bash
curl -i -X POST $BASE/catalogue/manufacturers -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"name":"Cipla"}'
curl -i -X POST $BASE/catalogue/salts -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"name":"Paracetamol"}'
```

Expected: 201 `{id, name, is_active: true}` for each. Repeat each: 422
"Manufacturer already exists." / "Salt already exists.".

### Step 4 — Product (medicine)

Replace `<SALT_ID>` with the salt id from step 3.

```bash
curl -i -X POST $BASE/catalogue/products -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"name":"Dolo 650","product_type":"medicine","manufacturer_id":null,"base_unit":"tablet","hsn_code":"30049099","schedule":"H","gst_rate_basis_points":500,"salts":[{"salt_id":"<SALT_ID>","strength":"650mg"}],"pack_units":[{"name":"strip","factor":10,"barcode":"8901234567890"}]}'
```

Expected: 201 `ProductOut` with `manufacturer_name`, `salts`, `pack_units`.
Checks in DB: one `product`, one `product_composition`, one `pack_unit`;
audit `product.created`.

Also create an `other` product for basic tests:

```bash
curl -i -X POST $BASE/catalogue/products -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"name":"Surgical Gloves","product_type":"other","manufacturer_id":null,"base_unit":"pair","hsn_code":"4015","schedule":null,"gst_rate_basis_points":500,"salts":[],"pack_units":[{"name":"box","factor":50,"barcode":null}]}'
```

UI flow: header "Catalogue" -> "Add product" -> fill form -> "Create
product". Expected: product appears in table; duplicate name triggers client
warning "Possible duplicate: ..." from `/catalogue/products/duplicate-check`.

Verify read/update:

```bash
curl -i "$BASE/catalogue/products?search=Dolo" -H "$AUTH"
curl -i -X PATCH $BASE/catalogue/products/<PRODUCT_ID> -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"hsn_code":"30049099","is_active":true}'
```

Expected: 200 lists / updated product.

### Step 5 — Opening stock batch

Replace `<PRODUCT_ID>`.

```bash
curl -i -X POST $BASE/stock/batches -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"product_id":"<PRODUCT_ID>","batch_no":"DOL-01","expiry_date":"2027-12-31","mrp_paise":3000,"purchase_rate_paise":1800,"opening_qty_base":100,"rack":"A1"}'
```

Expected: 201 `BatchOut` with `qty_on_hand: 100`. DB: one `batch` with
`qty_on_hand=100`; one `stock_ledger` row `movement_type='opening'`,
`quantity_delta=100`, `balance_after=100`.

UI flow: Catalogue -> "Opening stock" tab -> select product, batch `DOL-01`,
expiry `2027-12-31`, MRP `30`, Cost `18`, Opening qty `100`, Rack `A1` ->
"Create opening batch".

### Step 6 — Batches, ledger, quarantine, adjustments

```bash
curl -i "$BASE/stock/batches?in_stock_only=true" -H "$AUTH"
curl -i "$BASE/stock/ledger?limit=50" -H "$AUTH"
curl -i -X PATCH $BASE/stock/batches/<BATCH_ID> -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"rack":"A2","mrp_paise":3000}'
curl -i -X POST $BASE/stock/batches/<BATCH_ID>/quarantine -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"reason":"Damaged carton"}'
curl -i -X POST $BASE/stock/batches/<BATCH_ID>/release -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"note":"Checked and released"}'
curl -i -X POST $BASE/stock/adjustments -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"batch_id":"<BATCH_ID>","quantity_delta":-2,"reason":"Two strips damaged","reason_code":"damage"}'
```

Expected: 200 for list/read/update/quarantine/release (quarantine and release
return 200, not 201); 201 for adjustment `LedgerOut` with
`movement_type: "adjustment_out"`, `quantity_delta: -2`, `balance_after: 98`.
DB: batch quantity 98; two new ledger rows (opening + adjustment, plus none
from quarantine).

The `reason_code` must be one of `damage`, `expiry_writeoff`, `theft`,
`count_correction`, `other` (`domain/stock.py`). The Catalogue UI currently
offers different codes; use the API or choose `damage`/`other` in the UI to
avoid the documented mismatch.

### Step 7 — Create staff users and test role access

```bash
curl -i -X POST $BASE/users -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"username":"neha","full_name":"Neha Patel","password":"Sample@1234","role":"Cashier","must_change_password":false}'
curl -i -X POST $BASE/users -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"username":"vikram","full_name":"Vikram Singh","password":"Sample@1234","role":"Inventory","must_change_password":false}'
```

Expected: 201 for each. Login as each to get tokens:

```bash
curl -i -X POST $BASE/auth/login -H "Content-Type: application/json" \
  -d '{"username":"neha","password":"Sample@1234"}'
```

Use the Manager/Pharmacist/Inventory users as needed for later role tests.
Role management:

```bash
curl -i $BASE/roles -H "$AUTH"
curl -i -X PUT $BASE/roles/<ROLE_ID>/permissions -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"permissions":["sales.bill","sales.sell_scheduled","sales.cancel_or_refund","purchases.post","stock.adjust","reports.view_cost_and_profit","catalogue.manage"]}'
```

Expected: 200 `RoleOut`. Removing `admin.users_licence_restore` from the Owner
role returns 422.

### Step 8 — Supplier and purchase invoice

```bash
curl -i -X POST $BASE/suppliers -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"name":"Sri Balaji Distributors","phone":"04023456789","gstin":"36ABCDE1234F1Z5","address":"Hyderabad"}'
```

Expected: 201 `SupplierOut` with `balance_paise: 0`.

Post purchase (replace `<SUPPLIER_ID>`, `<PRODUCT_ID>`):

```bash
curl -i -X POST $BASE/purchases/invoices -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"supplier_id":"<SUPPLIER_ID>","supplier_invoice_no":"SB-1001","invoice_date":"2026-12-20","lines":[{"product_id":"<PRODUCT_ID>","batch_no":"DOL-02","expiry_date":"2028-06-30","mrp_paise":3000,"quantity_base":20,"free_qty_base":2,"purchase_rate_paise":1800,"gst_rate_basis_points":500}]}'
```

Expected: 201 `PurchaseInvoiceOut` with `invoice_no` like `0001`, subtotal
36000 paise, tax 1800 paise, total 37800 paise; line `effective_cost_paise`
= round(37800 / 22) = 1718. DB: new batch `DOL-02` qty 22, purchase rate
1718; `stock_ledger` row `purchase` +22; supplier balance 37800.

Verify:

```bash
curl -i $BASE/purchases/invoices -H "$AUTH"
curl -i $BASE/purchases/dues -H "$AUTH"
```

Expected: list includes the invoice; dues shows supplier outstanding 37800.

Supplier payment:

```bash
curl -i -X POST $BASE/suppliers/<SUPPLIER_ID>/payments -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"amount_paise":10000,"paid_on":"2026-12-21","mode":"bank","reference":"NEFT-1","note":"Part payment"}'
```

Expected: 201; supplier balance becomes 27800.

Purchase return (get `<INVOICE_ID>` and `<INVOICE_LINE_ID>` from the invoice
response):

```bash
curl -i -X POST $BASE/purchases/returns -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"invoice_id":"<INVOICE_ID>","return_date":"2026-12-22","reason":"Short supply","lines":[{"invoice_line_id":"<INVOICE_LINE_ID>","quantity_base":2}]}'
```

Expected: 201 `PurchaseReturnOut` with debit note number like `0001`; stock
decreases by 2 (`purchase_return` ledger); supplier balance reduced.

### Step 9 — Customer and credit

```bash
curl -i -X POST $BASE/customers -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"name":"Ravi Kumar","phone":"9876543210","credit_limit_paise":100000}'
```

Expected: 201 `CustomerOut` with `credit_limit_paise: 100000`,
`balance_paise: 0`, `available_credit_paise: 100000`.

Read/update:

```bash
curl -i "$BASE/customers?search=Ravi" -H "$AUTH"
curl -i -X PATCH $BASE/customers/<CUSTOMER_ID> -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"credit_limit_paise":200000}'
```

### Step 10 — Cash shift open, movement, close

```bash
curl -i -X POST $BASE/cash-shifts -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"counter_name":"Main","opening_float_paise":200000}'
```

Expected: 201 `CashShiftOut` with `status: "open"`.

```bash
curl -i -X POST $BASE/cash-shifts/<SHIFT_ID>/movements -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"movement_type":"expense","amount_paise":5000,"reason":"Cleaning supplies","reference":null}'
```

Expected: 201 `CashMovementOut`.

Close shift (replace `<SHIFT_ID>`):

```bash
curl -i -X POST $BASE/cash-shifts/<SHIFT_ID>/close -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"counted_cash_paise":195000,"closing_note":"Matched"}'
```

Expected: 200 `CashShiftOut` with `status: "closed"`. If cash sales happened
during the shift, `expected_cash_paise` = opening float + cash sales - cash
refunds - expenses - withdrawals. A counted amount different from expected
with a null/blank `closing_note` returns 422.

UI alternative: header "Cash" -> fill Counter/Opening float -> "Open shift";
record movement; count cash -> "Close shift".

### Step 11 — Held bill and direct sale

Held bill (replace IDs; `request_key` must be unique, use a UUID):

```bash
curl -i -X POST $BASE/sales/held-bills -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"request_key":"11111111-1111-4111-8111-111111111111","sale_date":"2026-12-22","customer_id":null,"customer_name":null,"customer_phone":null,"customer_state":null,"prescriber_name":null,"prescriber_reg_no":null,"prescription_ref":null,"lines":[{"product_id":"<PRODUCT_ID>","batch_id":null,"quantity_base":2,"unit_price_paise":3000,"discount_paise":0,"batch_override_reason":null}]}'
```

Expected: 201 `SaleInvoiceOut` with `status: "held"`, `invoice_no: null`,
computed totals (taxable 5714, tax 286, cgst/sgst 143 each, total 6000 for
rate 500).

Update held bill: `PUT /sales/held-bills/<BILL_ID>` with the same body shape.
Discard: `DELETE /sales/held-bills/<BILL_ID>` -> 204, then `GET` shows it is
gone. Finalise: `POST /sales/held-bills/<BILL_ID>/finalise` with
`{"payments":[{"mode":"cash","amount_paise":6000,"reference":null}],"supervisor_username":null,"supervisor_password":null}`
-> 200 with invoice number, status `finalised`, stock reduced.

Direct finalised sale (cash, full payment):

```bash
curl -i -X POST $BASE/sales/invoices -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"request_key":"22222222-2222-4222-8222-222222222222","sale_date":"2026-12-22","customer_id":null,"customer_name":null,"customer_phone":null,"customer_state":null,"prescriber_name":"Dr Rao","prescriber_reg_no":"TS-12345","prescription_ref":"RX-1","lines":[{"product_id":"<PRODUCT_ID>","batch_id":null,"quantity_base":1,"unit_price_paise":3000,"discount_paise":0,"batch_override_reason":null}],"payments":[{"mode":"cash","amount_paise":3000,"reference":null}],"supervisor_username":null,"supervisor_password":null}'
```

Expected: 201 with `status: "finalised"`, `invoice_no` from the
`sales_invoice` series, FEFO batch chosen (earliest expiry with stock),
`paid_paise: 3000`, `balance` not created. DB: batch qty reduced by 1; one
`sale` ledger row; one `sale_payment`; audit `sale.finalised`.

Repeat the same POST with the same `request_key`: expected 201? No — the
endpoint always returns the existing invoice with HTTP 201 because the
route's status code is fixed; verify that only one invoice exists
(idempotency). The second call returns the same invoice id and does not move
stock again.

Credit sale (partial payment, omit `credit` from payments):

```bash
curl -i -X POST $BASE/sales/invoices -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"request_key":"33333333-3333-4333-8333-333333333333","sale_date":"2026-12-22","customer_id":"<CUSTOMER_ID>","customer_name":"Ravi Kumar","customer_phone":"9876543210","customer_state":"Telangana","prescriber_name":null,"prescriber_reg_no":null,"prescription_ref":null,"lines":[{"product_id":"<PRODUCT_ID>","batch_id":null,"quantity_base":1,"unit_price_paise":3000,"discount_paise":0,"batch_override_reason":null}],"payments":[{"mode":"cash","amount_paise":1000,"reference":null}],"supervisor_username":null,"supervisor_password":null}'
```

Expected: 201; `paid_paise: 1000`; credit 2000 added to
`customer_ledger` (`entry_type: "sale"`, `amount_paise: 2000`,
`balance_after: 2000`). Customer `balance_paise` 2000, available credit
198000.

Check reads:

```bash
curl -i $BASE/sales/invoices -H "$AUTH"
curl -i $BASE/sales/invoices/<INVOICE_ID> -H "$AUTH"
curl -i $BASE/sales/held-bills -H "$AUTH"
curl -i $BASE/sales/h1-register -H "$AUTH"
```

Expected: lists/rows as created. H1 register is empty unless a Schedule H1
product was sold.

UI flow: header "Billing" -> New bill -> search and pick product -> batch qty
price -> "Add to bill" -> enter payment amounts equal to cart total -> "Save
bill". Expected: switches to Invoices and shows the new invoice number. Note
the UI credit-mode bug; for a credit bill use the API or leave the Credit
field empty and accept the "Payment total does not equal bill total" message
blocking the UI path. `[TODO / UNCLEAR IN CODE]`

### Step 12 — Sale return (credit note)

Use a finalised invoice and one of its line ids:

```bash
curl -i -X POST $BASE/sales/returns -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"request_key":"44444444-4444-4444-8444-444444444444","invoice_id":"<INVOICE_ID>","return_date":"2026-12-22","reason":"Customer changed mind","refund_mode":"cash","refund_reference":null,"lines":[{"invoice_line_id":"<INVOICE_LINE_ID>","quantity_base":1,"restock":true}]}'
```

Expected: 201 `SaleReturnOut` with `credit_note_no`; stock increases by 1
(`sale_return` ledger movement, restock true); totals apportioned; audit
`sale.returned`. Restock false: no stock change. Refund mode `credit` without
a customer on the invoice returns 422.

### Step 13 — Customer collection

```bash
curl -i -X POST $BASE/customers/<CUSTOMER_ID>/payments -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"amount_paise":1000,"received_on":"2026-12-22","mode":"cash","reference":null,"note":"Part collection"}'
```

Expected: 201 `CustomerPaymentOut`; `customer_ledger` gets `collection` entry
-1000, `balance_after` reduced. Verify:

```bash
curl -i $BASE/customers/<CUSTOMER_ID>/ledger -H "$AUTH"
curl -i $BASE/customers/ageing -H "$AUTH"
```

### Step 14 — Stock count workflow

Create a count for rack `A1` (a batch was placed on rack A1/A2 in step 6; set
a rack if needed with `PATCH /stock/batches/{id}` first):

```bash
curl -i -X POST $BASE/stock/counts -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"rack":"A2","note":"Monthly count"}'
```

Expected: 201 `StockCountOut` with `status: "draft"` and one line per batch on
that rack.

Record counts (`PUT /stock/counts/{id}/counts`) with body
`{"lines":[{"line_id":"<LINE_ID>","counted_qty_base":N}]}` -> 200, status
stays `draft`, line `difference_qty_base` computed.

Review (`POST /stock/counts/{id}/review`) -> 200, status `reviewed`; fails
422 if any line has no counted quantity.

Reconcile (`POST /stock/counts/{id}/reconcile`) -> 200, status `reconciled`;
posts `adjustment_in`/`adjustment_out` ledger rows for differing lines.
Needs `stock.adjust` and value <= 50,000 paise unless the caller has admin.

UI note: the Review button is unreachable because of the status check
mismatch. Test this flow via API. `[TODO / UNCLEAR IN CODE]`

### Step 15 — Reports and exports

```bash
curl -i "$BASE/reports/sales-summary?from_date=2026-12-01&to_date=2026-12-31" -H "$AUTH"
curl -i "$BASE/reports/purchases-summary" -H "$AUTH"
curl -i "$BASE/reports/gst-summary" -H "$AUTH"
curl -i "$BASE/reports/profit" -H "$AUTH"
curl -i "$BASE/reports/stock-valuation" -H "$AUTH"
curl -i "$BASE/reports/staff-sales" -H "$AUTH"
curl -i -OJ "$BASE/reports/sales-summary/export?format=csv" -H "$AUTH"
```

Expected: 200 JSON summaries; export 200 with Content-Disposition filename
`sales-summary-<timestamp>.csv`. Test formats `xlsx` and `pdf` too. A user
without `reports.view_cost_and_profit` gets 403 on `/reports/profit`,
`/reports/stock-valuation` and their exports.

UI flow: header "Reports" -> pick tabs -> set From/To -> click export buttons
-> file downloads.

### Step 16 — Alerts and batch recall

```bash
curl -i "$BASE/alerts?as_of=2026-12-23" -H "$AUTH"
curl -i "$BASE/stock/recall?batch_no=DOL" -H "$AUTH"
```

Expected: 200 `AlertsOut` with `low_stock_threshold_base` and lists;
200 `RecallResultOut` with matching batches, purchases and sales.

### Step 17 — Backups, restore, delete

```bash
curl -i -X POST $BASE/backups -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"passphrase":"Medistore@2026"}'
curl -i $BASE/backups -H "$AUTH"
curl -i $BASE/backups/passphrase -H "$AUTH"
curl -i -X POST $BASE/backups/verify -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"passphrase":"Medistore@2026","file_name":"<BACKUP_FILE_NAME>"}'
```

Expected: 201 `BackupOut` with `file_name` like
`medistore-20261223-120000.mdb`, size, sha256, audit info; list includes it;
passphrase returns the app-managed passphrase; verify returns 200 with schema
revision. Wrong passphrase returns 422 "Backup passphrase is wrong or the
file is damaged.".

Restore:

```bash
curl -i -X POST $BASE/backups/restore -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"passphrase":"Medistore@2026","file_name":"<BACKUP_FILE_NAME>"}'
```

Expected: 200 with `safety_copy` name and message "Database restored. Reload
the window to see the restored data." Check that data returns to the backup
state (for example a product created after the backup is gone) and that a
safety copy file exists under `<data_dir>/backups/`.

Delete:

```bash
curl -i -X DELETE "$BASE/backups/<BACKUP_FILE_NAME>" -H "$AUTH"
```

Expected: 204; backup removed, list no longer shows it.

UI flow: header "System" -> "Backup and restore" tab -> forms as above.

### Step 18 — Licence, update verification, diagnostics, jobs

```bash
curl -i $BASE/licence -H "$AUTH"
curl -i $BASE/system/integrity -H "$AUTH"
curl -i $BASE/system/diagnostics -H "$AUTH"
curl -i -X POST $BASE/jobs/run -H "$AUTH" -H "Content-Type: application/json" -d '{"run_backup":true}'
```

Expected: 200; licence `status: "trial"` on a fresh database (creates
`licence_trial_started` setting); integrity `ok: true`; diagnostics counts and
latest backup; jobs run returns integrity, sessions revoked and backup file
name.

Generate and activate a test licence with the vendor tool (see
[05-subscriptions-and-entitlements.md](./05-subscriptions-and-entitlements.md)
for the full commands). After activation, `GET /licence` shows
`status: "active"`. Invalid token: 422.

Verify update package:

```bash
curl -i -X POST $BASE/updates/verify -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"package":"<signed package text>"}'
```

Expected: 200 with version, `is_newer`, notes, sha256, url. Invalid token:
422 "Update package is not valid or its signature does not match.".

### Step 19 — Audit, roles, users

```bash
curl -i "$BASE/audit?limit=20" -H "$AUTH"
curl -i $BASE/audit/verify -H "$AUTH"
```

Expected: audit list newest first; verify `valid: true`, `entries` count,
`broken_at_seq: null`, `head_hash`.

User maintenance:

```bash
curl -i -X POST $BASE/users/<USER_ID>/reset-password -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"new_password":"NewPass@123"}'
curl -i -X POST $BASE/users/<USER_ID>/unlock -H "$AUTH"
curl -i -X PATCH $BASE/users/<USER_ID> -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"is_active":false}'
curl -i -X PATCH $BASE/users/<USER_ID> -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"is_active":true}'
```

Expected: 200 each. Disabling revokes sessions; reset password revokes
sessions and sets `must_change_password: true`.

### Step 20 — Logout

```bash
curl -i -X POST $BASE/auth/logout -H "$AUTH"
curl -i $BASE/auth/me -H "$AUTH"
```

Expected: logout 204; then `/auth/me` 401 "Session is not valid. Sign in
again.".

---

## 4. Negative and edge-case tests

### 4.1 Authentication and session

| Test | Request | Expected |
|---|---|---|
| Missing token | `GET /users` without `Authorization` | 401 "Sign in required." |
| Bad token | `GET /auth/me` with `Authorization: Bearer bad` | 401 "Session is not valid. Sign in again." |
| Wrong password | `POST /auth/login` with bad password | 401 "Invalid username or password."; audit `auth.login_failed` |
| Account lock | 5 bad logins then a correct login | 5th failure sets `locked_until`; subsequent correct login returns 423 "Account locked after too many failed attempts. Ask the owner."; Owner unlock via `POST /users/{id}/unlock` restores access |
| Disabled account | login as disabled user | 403 "This account is disabled." |
| Idle lock | wait more than `session_idle_minutes` (default 5) then call any endpoint | 423 "Session locked after idle time. Unlock with your password."; `POST /auth/unlock` with correct password returns 200 and writes audit `auth.session_unlocked` |
| Second owner setup | `POST /setup/owner` after owner exists | 409 "An owner account already exists." |
| Duplicate username | `POST /users` with existing username | 409 "This username is already in use." |
| Short password | `POST /users` with `"short"` | FastAPI 422 (Pydantic min_length 8) in API; 422 domain "Password must have at least 8 characters." for domain-checked paths |
| Invalid username | `POST /users` with `"AB"` | 422 "Username must be 3 to 50 characters: letters, digits, dot, dash or underscore." |
| Demote last Owner | `PATCH /users/{owner_id}` with `{"role":"Manager"}` as the only active Owner | 422 "At least one active Owner account is required." |

### 4.2 Authorization by role

Log in as `neha` (Cashier) and `vikram` (Inventory) from step 7, then:

| Test | Caller | Request | Expected |
|---|---|---|---|
| Cashier opens purchase | Cashier | `POST /suppliers` | 403 "You do not have permission for this action." |
| Cashier lists users | Cashier | `GET /users` | 403 |
| Cashier edits product | Cashier | `POST /catalogue/products` | 403 |
| Cashier adjusts stock | Cashier | `POST /stock/adjustments` | 403 |
| Cashier posts return | Cashier | `POST /sales/returns` | 403 (no `sales.cancel_or_refund`) |
| Inventory opens bill | Inventory | `POST /sales/invoices` | 403 (no `sales.bill`) |
| Inventory creates product | Inventory | `POST /catalogue/products` | allowed (has `catalogue.manage`) but opening batch with stock needs `stock.adjust` -> 403 "You do not have permission to add opening stock." for `POST /stock/batches` with `opening_qty_base > 0` |
| Inventory opens shift | Inventory | `POST /cash-shifts` | 403 (no `sales.bill`) |
| Non-owner reads settings | Cashier | `GET /settings` | 200 (any signed-in user can read) |
| Non-owner writes settings | Cashier | `PUT /settings/gst` | 403 |
| Cost report for Cashier | Cashier | `GET /reports/profit` | 403 "You do not have permission to view cost and profit." |
| Licence activation by non-owner | Cashier | `POST /licence/activate` | 403 |
| Adjustment above ₹500 by Manager | Manager | `POST /stock/adjustments` with value > 50000 paise | 403 "Stock adjustment above 50000 paise needs the Owner." |
| Headers on any response | any | inspect response | `x-content-type-options: nosniff`, `x-frame-options: DENY`, `referrer-policy: no-referrer`, `cross-origin-opener-policy: same-origin`, `permissions-policy: camera=(), microphone=(), geolocation=()`, `X-Request-ID` |
| Unknown Host header | any | `curl -H "Host: evil.example" $BASE/health` | 400 "Invalid Host header." |
| Oversized body | any | POST with Content-Length > 5,000,000 | 413 "Request body is too large." |

### 4.3 Validation and uniqueness by module

| Area | Bad input | Expected |
|---|---|---|
| Settings | `PUT /settings/shop_profile` with `pincode: "12345"` | 422 "Invalid shop_profile setting pincode: ..." |
| Settings | `gstin: "BAD"` | 422 invalid GSTIN message |
| Settings | unknown field `foo` | 422 (Pydantic `extra="forbid"`) |
| Tax rate | rate `10001` or `-1` | 422 (Pydantic ge/le) |
| Tax rate | `effective_to` before `effective_from` | 422 "Rate end date must not be before its start date." |
| Tax rate | overlapping period for same rate | 422 "This GST rate already has an overlapping period." |
| Manufacturer/Salt | duplicate name, different case | 422 "Manufacturer already exists." / "Salt already exists." |
| Product | medicine without schedule | 422 "Medicine needs a schedule: OTC, H, H1 or X." |
| Product | medicine without HSN | 422 "Medicine needs an HSN code." |
| Product | medicine without salts | 422 "Medicine needs at least one salt with strength." |
| Product | `other` with schedule or salts | 422 "Only medicines can have a drug schedule." / "Only medicines can have a salt composition." |
| Product | HSN `"12AB"` | 422 "HSN code must have 4 to 8 digits." |
| Product | GST rate not active in `tax_rate` | 422 "GST rate X% is not in the tax rate table for YYYY-MM-DD." |
| Pack unit | duplicate barcode across packs | 422 "Barcode is already used by another pack." |
| Batch | duplicate product + batch no + expiry | 422 "This product already has a batch with this number and expiry." |
| Batch | MRP 0 | 422 Pydantic ge=1 |
| Adjustment | delta 0 | 422 "Quantity change must not be zero." |
| Adjustment | negative delta larger than stock | 422 "Not enough stock in batch X. On hand: N, change: -M." |
| Quarantine | reason blank | 422 Pydantic min_length=1 |
| Quarantine twice | second call | 422 "Batch is already quarantined." |
| Release non-quarantined | release call | 422 "Batch is not quarantined." |
| Supplier | duplicate name | 422 "Supplier already exists." |
| Supplier | GSTIN not 15 alphanumerics | 422 "GSTIN must have 15 letters or digits." |
| Supplier payment | mode `"bitcoin"` | 422 "Payment mode must be cash, bank, upi, cheque or other." |
| Supplier payment | amount > balance | 422 "Payment is more than the supplier balance of N paise." |
| Purchase invoice | duplicate supplier invoice no | 422 "This supplier invoice is already posted." |
| Purchase invoice | empty lines | 422 Pydantic min_length=1 and domain "Purchase invoice needs at least one line." |
| Purchase invoice | qty 0 | 422 Pydantic ge=1 |
| Purchase return | return qty above remaining | 422 "Return quantity is more than the quantity left on this invoice line." |
| Purchase return | line from another invoice | 422 "Return line must belong to this purchase invoice." |
| Customer | duplicate phone | 422 "A customer with this phone already exists." |
| Customer | phone with letters | 422 "Phone has an unsupported character." |
| Customer | credit limit negative | 422 Pydantic ge=0 |
| Customer payment | amount > dues | 422 "Payment is more than the customer dues of N paise." |
| Customer payment | mode `"credit"` | 422 invalid mode |
| Cash shift | second open shift same counter | 422 "Counter Main already has an open shift." |
| Cash shift movement | shift closed | 422 "Shift is closed." |
| Cash shift close | close twice | 422 "Shift is already closed." |
| Cash shift close | difference without note | 422 "Closing note is required when the count is different from the expected cash." |
| Cash shift current | no open shift | 404 "No open shift for this counter." |
| Sale | empty lines | 422 Pydantic min_length=1 |
| Sale | product without in-stock batch and no batch id | 422 "No batch with stock is available for X." |
| Sale | explicit expired batch | 422 "Batch X is expired." |
| Sale | explicit quarantined batch | 422 "Batch X is quarantined." |
| Sale | batch of another product | 422 "Batch does not belong to this product." |
| Sale | non-FEFO batch without override reason | 422 "Batch override reason must not be empty." |
| Sale | price above MRP | 422 "Selling price cannot be more than the MRP of batch X." |
| Sale | discount above gross | 422 "Discount cannot be more than the line amount." |
| Sale | Schedule H without prescriber | 422 "Scheduled drugs need the prescriber name and registration number." |
| Sale | Schedule H1/X without patient name | 422 "Schedule H1 and X drugs need the patient name." |
| Sale | Cashier scheduled sale without/with wrong supervisor | 422 "A pharmacist must approve this scheduled sale." / "Supervisor sign-in failed." |
| Sale | supervisor is same user | 422 "Supervisor must be another user." |
| Sale | supervisor lacks `sales.sell_scheduled` | 422 "Supervisor cannot approve scheduled sales." |
| Sale | Cashier discount above 10% | 422 "Discount is above the limit of 10% for this role." |
| Sale | payment mode `"credit"` or `"crypto"` | 422 "Payment mode must be cash, card, upi, bank, cheque or other." |
| Sale | payments exceed total | 422 "Payments are more than the bill total." |
| Sale | unpaid with no customer | 422 "Payments must add up to the bill total. Choose a customer for a credit sale." |
| Sale | credit above limit | 422 "Credit sale is more than the credit left for X. Credit left: N paise." |
| Sale | inactive product/customer | 422 "Product X is not active." / "Customer is not active." |
| Held bill update/finalise/discard | finalised invoice id | 422 "Finalised invoices cannot be changed." |
| Sale return | return date before sale date | 422 "Return date cannot be before the sale date." |
| Sale return | qty above remaining | 422 "Return quantity is more than the quantity left on this invoice line." |
| Sale return | line from another invoice | 422 "Return line must belong to this invoice." |
| Sale return | credit refund without customer | 422 "A credit refund needs a sale to a customer." |
| Sale return | invalid refund mode | 422 "Refund mode must be cash, card, upi, bank, cheque, other or credit." |
| Number series | duplicate doc type + FY | 422 "A number series already exists for this document type and financial year." |
| Number series | lower next_number on PATCH | 422 "Next number cannot move backwards." |
| Stock count | rack with no batches | 422 "No batches are assigned to this rack." |
| Stock count | save on non-draft | 422 "Only a draft stock count can be changed." |
| Stock count | review with uncounted line | 422 "Count every line before review." |
| Stock count | reconcile non-reviewed | 422 (status check in `review_stock_count`/`reconcile_stock_count`) |
| Backup create | passphrase < 8 chars | 422 "Backup passphrase must have at least 8 characters." |
| Backup verify/restore | empty file_name and path | 422 "Give a backup file name or a file path." |
| Backup delete | path traversal name | 422 "Backup file name is not valid." |
| Reports | reversed dates | 422 "from_date must be on or before to_date." |
| Reports | unknown report export name | 404 "Report not found." |
| Licence | malformed token or wrong signature | 422 "Licence file is not valid or its signature does not match." |
| Licence | expired licence | 422 "Licence has expired." |
| Licence | wrong machine code | 422 "Licence belongs to a different computer." |
| Update | malformed package | 422 "Update package is not valid or its signature does not match." |

### 4.4 Deleting parents with active children

- There is no API to delete users, roles, products, batches, suppliers,
  customers, invoices, returns, payments or shifts. Attempting
  `DELETE /catalogue/products/{id}` or similar returns 405 Method Not
  Allowed. `[TODO / UNCLEAR IN CODE]`
- The only parent-like row with a delete endpoint is a held bill
  (`DELETE /sales/held-bills/{id}`). Its lines and payments are configured
  `ON DELETE CASCADE` and are removed with it. Deleting a finalised invoice
  is refused with 422 "Finalised invoices cannot be changed." (it uses the
  held-bill guard).
- Pack unit delete (`DELETE /catalogue/pack-units/{id}`) succeeds with 204 and
  is audited as `pack_unit.deleted`.
- Direct SQL deletion of a parent with `RESTRICT` children fails because
  `PRAGMA foreign_keys = ON`; for example deleting a batch with stock ledger
  rows fails with a foreign-key constraint error. Test carefully only on the
  temporary QA database.

### 4.5 UI-specific checks

| Check | Steps | Expected |
|---|---|---|
| Invalid login | Empty or wrong credentials | Red inline alert box with API message; no toast exists |
| Idle lock | Wait 5 minutes without input while signed in | "Screen locked" form; wrong password shows "Wrong password."; correct password returns to app |
| Product duplicate warning | Catalogue -> Add product with existing name "Dolo 650" | Red alert "Possible duplicate: Dolo 650"; product is not created |
| Batch payment mismatch on bill | Add ₹30 item, enter cash ₹20 | Red alert "Payment total ₹20.00 does not equal bill total ₹30.00"; no request is sent |
| Catalogue reason-code mismatch | Post adjustment with UI reason code `breakage` | API 422; the UI shows "Request failed" because detail is an array `[TODO / UNCLEAR IN CODE]` |
| Inventory Review button | Create a count, save counts | "Review" button stays disabled because it checks status `counted`, which the backend never sets `[TODO / UNCLEAR IN CODE]` |
| Rates series type | Create series with document `sale` | Series is listed, but posting a sale uses auto-created `sales_invoice` series, not this row `[TODO / UNCLEAR IN CODE]` |
| Restore reload | System -> Backups -> Restore | Confirmation dialog, success message with safety copy; the screen data refreshes only after reload |
