# Page-by-Page Functional Guide

## 0. How screens and access work

- **No URL routes exist.** The frontend is one page. `frontend/src/App.tsx`
  keeps a state variable `activeModule` with values `home`, `admin`,
  `catalogue`, `purchases`, `billing`, `customers`, `cash`, `inventory`,
  `alerts`, `configuration`, `settings`, `reports`, `system`. Each value
  renders one component inside `App.tsx`. There are no `react-router` routes
  and no deep links. `[TODO / UNCLEAR IN CODE]` (URL routing not implemented).
- **Session storage.** Login stores `medistore.sessionToken` and
  `medistore.sessionUser` in `sessionStorage` (`App.tsx`). On load the app
  calls `GET /auth/me`. Status 423 locks the screen; other errors clear the
  session.
- **Idle lock.** A client timer (`IDLE_MINUTES = 5` in `App.tsx`) locks the
  screen after 5 idle minutes. The backend also returns 423 when a session is
  idle longer than `session_idle_minutes` (default 5). Unlock calls
  `POST /auth/unlock` with the password.
- **Navigation gating.** Header buttons are shown only when the user has the
  needed permission. The backend still enforces every permission with
  `require_permission` in `backend/app/api/deps.py`. Frontend gating is only a
  convenience.
- **Feedback style.** There are no toast notifications. Errors appear in
  inline `role="alert"` boxes. Success messages appear in green inline boxes
  on Backups and Licence screens. Most save actions just refresh the table and
  switch tabs.
- **Error text from API.** `request()` in `frontend/src/api.ts` shows
  `body.detail` only when it is a string. FastAPI validation errors (422) have
  an array `detail`, so the UI shows "Request failed" instead of the field
  message. `[TODO / UNCLEAR IN CODE]`
- **Module tabs.** Each component keeps its own tab state. The URL does not
  change when tabs or modules change.

Common access keys used below:

| Key | Permission / condition | Source |
|---|---|---|
| Auth | Valid bearer token | `app/api/deps.py` |
| Bill | `sales.bill` | `app/api/billing.py` |
| Refund | `sales.cancel_or_refund` | `app/api/billing.py` |
| Purchase | `purchases.post` | `app/api/purchases.py` |
| Adjust | `stock.adjust` | `app/api/stock.py` |
| Catalogue | `catalogue.manage` | `app/api/catalogue.py` |
| Cost | `reports.view_cost_and_profit` | `app/api/reports.py` |
| Admin | `admin.users_licence_restore` | `app/api/users.py` and others |

Error status mapping (from `backend/app/api/errors.py`):

| Domain error | HTTP status |
|---|---|
| `InvalidInputError` | 422 |
| `NotFoundError` | 404 |
| `AlreadyInitializedError`, `DuplicateUsernameError` | 409 |
| `InvalidCredentialsError`, `SessionInvalidError` | 401 |
| `AccountDisabledError`, `PermissionDeniedError` | 403 |
| `AccountLockedError`, `SessionLockedError` | 423 |
| FastAPI/Pydantic request validation | 422 |
| Other `DomainError` | 400 |
| Unknown `Host` header (hardening) | 400 |
| Body above 5,000,000 bytes | 413 |

---

## 1. Session screens (Sign in, First-time setup, Screen locked)

**Component:** `frontend/src/App.tsx` (single component, conditional renders).
**Route URL:** none (root page state).
**Access:** Public for sign in and first-time setup; screen lock needs an
existing token.

### Purpose and flow

1. **Sign in**: enter username and password, click "Sign in". Success stores
   the token and opens Home. Error shows the backend message in a red box.
2. **First-time setup**: click "First-time setup" on the sign-in form. Enter
   full name, username, password, then "Create owner account". On success the
   form returns to sign in with the message "Owner account created. Sign in to
   continue." The button is visible even after an owner exists; the API then
   returns 409 "An owner account already exists." `[TODO / UNCLEAR IN CODE]`
   (no pre-check that setup is still needed).
3. **Screen locked**: shown after idle time or when `/auth/me` returns 423.
   Enter the password and click "Unlock" (`POST /auth/unlock`), or click
   "Sign in as another user" which logs out.

### Forms and fields

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Username (sign in) | text | yes | Server: 1 to 50 chars; normalized to lowercase; unknown user -> 401 "Invalid username or password." | empty |
| Password (sign in) | password | yes | Server: 1 to 200 chars; wrong password increments `failed_login_count`; 5 failures lock account 15 min (`config.py` defaults) | empty |
| Full name (setup) | text | yes | Client `required`; server stripped, non-empty, max 100 | empty |
| Username (setup) | text | yes | Client `required`, `minLength=3`; server `^[a-z0-9][a-z0-9._-]{2,49}$` after lowercase | empty |
| Password (setup) | password | yes | Client `required`, `minLength=8`; server 8 to 200 chars | empty |
| Password (unlock) | password | yes | Server: 1 to 200 chars; wrong password -> 401 "Wrong password." | empty |

### Actions and endpoints

| Action | Endpoint | Success | Errors |
|---|---|---|---|
| Sign in | `POST /auth/login` | 200 `{token, expires_at, user}`; UI opens Home | 401 wrong credentials; 403 disabled account; 423 locked account |
| Create owner | `POST /setup/owner` | 201 `UserOut`; UI shows "Owner account created. Sign in to continue." | 409 owner exists; 422 invalid username/password/full name |
| Validate session | `GET /auth/me` | 200 `UserInfo` | 401 invalid/expired session (UI clears session); 423 idle lock (UI shows lock screen) |
| Unlock | `POST /auth/unlock` | 200 `UserInfo` | 401 wrong password or bad session; 423 locked |
| Change password | `POST /auth/change-password` | 200 `UserInfo`; clears `must_change_password`; revokes other sessions | 401 wrong current password or bad session; 422 new password too short |
| Sign out | `POST /auth/logout` | 204; UI clears storage even if call fails | — |

Notes:

- The header has a "Change password" button for every signed-in user. It
  opens a small form with current, new and confirm password fields. On
  success the stored user is updated and the form closes.
- `must_change_password` is returned in `UserInfo` and shown in the form as a
  warning when it is true. The new endpoint clears it.
- No "forgot password" flow. The Owner resets staff passwords from Admin.

---

## 2. Home

**Component:** `frontend/src/App.tsx` (`activeModule === "home"`).
**Route URL:** none.
**Access:** Any signed-in user.

**Purpose:** Welcome card grid. Shows tiles only for allowed modules:
Alerts, Billing, Customers, Purchases, Inventory, Catalogue, Reports. The same
gating rules as the header apply.

**Actions:** Tile click sets `activeModule`. No API calls.

---

## 3. Alerts

**Component:** `frontend/src/Alerts.tsx`.
**Route URL:** none.
**Access:** Any signed-in user (header button always shown).
**API:** `GET /alerts?as_of=YYYY-MM-DD`.

### Purpose and how to use

Pick an "As of date" (default today) to load a stock attention list. Cards
show counts for low stock, expired, expiring within 30, 31–60, 61–90 days,
and non-moving. Tables below list the rows. The query is read-only.

### Fields

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| As of date | date | no | Server accepts `as_of: date`; invalid date format -> 422 | Today (`new Date().toISOString().slice(0,10)`) |

### Rules applied by the backend (`app/domain/alerts.py`)

- Low stock: active products whose sellable (non-quarantined, non-expired)
  stock is below `low_stock_threshold_base` (default 10 from `config.py`).
- Expiry buckets: batches with stock; `days_left < 0` is expired, `<=30`,
  `<=60`, `<=90` map to the three windows.
- Non-moving: batches with stock and no `sale` ledger movement in 90 or
  180 days.

### Actions

| Action | Endpoint | Success | Errors |
|---|---|---|---|
| Load alerts | `GET /alerts` | 200 `AlertsOut` | Auth errors |

---

## 4. Billing

**Component:** `frontend/src/Billing.tsx`.
**Route URL:** none (`activeModule === "billing"`).
**Access:** Header requires `sales.bill`. Tabs "New bill", "Held bills" and
"Returns" call bill/refund APIs; "Invoices" and "H1 register" are read for any
signed-in user but appear only when Billing is reachable.

### 4.1 Tab: New bill

**Purpose and flow**

1. Type in "Search or scan product". The client filters the loaded active
   product list by name (first 12 matches). There is no barcode API call here;
   the barcode lookup endpoint exists at `GET /catalogue/barcode/{barcode}` but
   the screen does not use it. `[TODO / UNCLEAR IN CODE]`
2. Click a product. The app loads in-stock batches
   (`GET /stock/batches?product_id=...&in_stock_only=true`), removes
   quarantined ones, sorts by expiry (FEFO), selects the first batch, and
   fills the sale price with batch MRP / 100.
3. Choose batch, quantity, and sale price. Click "Add to bill". If the chosen
   batch is not the first FEFO batch, a "Batch override reason" is required
   (client check, server re-checks).
4. Fill customer, prescription and payment details in the right panel. Remove
   wrong lines from the cart table.
5. Click "Save & print" (`POST /sales/invoices`) or "Hold"
   (`POST /sales/held-bills`). On save the cart clears and the screen switches
   to "Invoices". If `printers.auto_print` is true, the screen then calls
   `POST /sales/invoices/{invoice_id}/print`, and the backend sends the saved
   bill directly to the selected Windows thermal printer queue. On hold the
   screen switches to "Held bills".

The cart line has an "Edit" button. The inline editor changes product, batch,
quantity, unit price, discount (₹ per line) and batch override reason. The
backend receipt builder (`app/printing/receipt.py`) uses the shop name,
address, phone, GSTIN and drug licence from settings as the header, the
customer details, date/time, medicine lines with batch/expiry/HSN/GST, totals,
payments and the `invoice_layout.footer_note` as the footer. It reads the saved
invoice from SQLite and never recalculates tax or totals.

Printing goes through `app/printing/spooler.py` (pywin32 `win32print`, RAW
ESC/POS job). It needs the HPRT Windows driver installed and selected in
Settings > Printers. See `docs/PRINTER_SETUP.md` for setup and the hardware
test checklist. If printing fails, the sale stays saved and the screen shows
"Bill ... saved. Printing failed: ..." with **Retry printing**.

**Fields and validation**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Search or scan product | text | no | Client filters loaded products by name substring, max 12 shown | empty |
| Batch | select | yes for "Add to bill" | Server: `batch_id` null chooses FEFO; explicit batch must belong to product, `expiry_date >= sale_date`, not quarantined, `qty_on_hand > 0`; non-FEFO choice needs `batch_override_reason` (1 to 200 chars) | First FEFO batch (`Billing.tsx`, `domain/billing.py:_prepare_lines`) |
| Quantity | number min 1 | yes | Client integer >= 1; server whole number >= 1 | "1" |
| Sale price ₹ | number min 0 step 0.01 | yes | Server `unit_price_paise >= 0` and `<= batch.mrp_paise` ("Selling price cannot be more than the MRP") | Selected batch MRP / 100 |
| Batch override reason | text (shown only when batch differs from FEFO) | yes when overriding | Client requires non-empty; server 1 to 200 chars when override | empty |
| Customer | select | no | Server: `customer_id` must exist and be active; used for credit sales | Walk-in (empty) |
| Customer name | text | no | Server max 120; required for Schedule H1/X drugs | empty; filled from selected customer |
| Phone | text | no | Server max 30 | empty; filled from selected customer |
| State | text | no | Server max 80; used for inter-state IGST when it differs from shop GST state `[TODO / UNCLEAR IN CODE]` see note below | empty |
| Prescriber | text | no | Optional, even for scheduled drugs | empty |
| Reg. no. | text | no | Optional; server max 60 | empty |
| Prescription ref. | text | no | Server max 60 | empty |
| Cash ₹ | number (in payment panel) | no | Each payment amount `>= 1` paise; mode `cash` | empty |
| UPI ₹ | number | no | Mode `upi` | empty |
| Card ₹ | number | no | Mode `card` | empty |
| Credit ₹ | number | no | **Gap:** the UI sends mode `credit`; backend `PAYMENT_MODES` is `cash, card, upi, bank, cheque, other` and rejects `credit` with 422. Credit is instead computed as unpaid total on the server. `[TODO / UNCLEAR IN CODE]` | empty |
| Payment reference | text | no | Server max 60; same reference copied to each row | empty |
| Supervisor username | text | optional | Shown when the cart has a scheduled drug. If supplied, must be another active user with `sales.sell_scheduled`; backend rejects self-approval | empty |
| Cart line Edit | button | n/a | Opens inline editor for product, batch, quantity, unit price, discount (₹ per line) and batch override reason | n/a |
| Supervisor password | password | optional | Verified against supervisor hash when a username is supplied; failure -> 422 "Supervisor sign-in failed." | empty |

Cart payment check in UI: sum of payment rows must equal the displayed cart
total (`unit_price - discount` × qty, excluding tax display; server computes
tax-inclusive split). If not equal, UI shows
"Payment total ₹X does not equal bill total ₹Y".

Inter-state rule: `_is_inter_state` compares the customer state with the shop
GST state from settings (`app/domain/billing.py`). `[TODO / UNCLEAR IN CODE]`
The exact state comparison depends on shop profile state text; verify before
relying on IGST from UI.

**Server business rules on finalisation (`domain/billing.py`)**

- Prices are tax-inclusive. Taxable and tax split: `taxable = net * 10000 /
  (10000 + gst_bp)` rounded; intra-state splits tax into equal CGST/SGST,
  inter-state puts all tax in IGST.
- Any schedule H/H1/X line requires caller `sales.sell_scheduled`; prescriber and registration details are optional; H1/X also need `customer_name` (patient name).
- Supervisor username/password is optional for scheduled lines. If a username is supplied, the backend checks the password and permission.
- Discount above role limit rejected; see the table in
  `00-INDEX.md`.
- Payment modes allowed: `cash, card, upi, bank, cheque, other`. Payments
  more than total rejected. Unpaid remainder becomes customer credit; requires
  `customer_id`, active customer, and `balance + credit <= credit_limit`.
- Stock moves only on finalisation (`sale` ledger entry, `-quantity_base`).
- Invoice number comes from `take_next_number("sales_invoice")` and financial
  year from `current_financial_year(sale_date)` (April–March).
- `request_key` is unique; a repeated key returns the existing invoice
  (idempotency).
- Finalised invoices cannot be changed.

**Actions**

| Action | Endpoint | Success | Errors / UI |
|---|---|---|---|
| Load products/customers/bills | `GET /catalogue/products`, `GET /customers`, `GET /sales/held-bills`, `GET /sales/invoices`, `GET /sales/h1-register`, `GET /sales/returns` | 200 lists | Inline error |
| Choose product | `GET /stock/batches?product_id=&in_stock_only=true` | 200 batches | Inline error |
| Add to bill | none (client state) | Line added | Inline messages for missing batch/qty or missing override reason |
| Save & print | `POST /sales/invoices`, then `POST /sales/invoices/{id}/print` when `auto_print` is on | 201 `SaleInvoiceOut`; cart resets; view switches to Invoices; print notice shows success or failure with Retry | 403 no bill permission; 422 rule failures; 404 missing product/batch/customer; 401/423 session; print errors -> 422 no printer, 503 offline/submission |
| Hold bill | `POST /sales/held-bills` | 201 held invoice; view switches to Held bills | Same class of errors |

### 4.2 Tab: Held bills

**Purpose:** List held bills (`GET /sales/held-bills`) with Resume, Finalise
cash, and Discard.

| Action | Endpoint | Success | Errors / notes |
|---|---|---|---|
| Resume | none | Copies held bill fields and lines into New bill cart and switches tab | Does not call `PUT /sales/held-bills/{id}`; saving creates a new bill. Update API exists but no UI uses it. `[TODO / UNCLEAR IN CODE]` |
| Finalise cash | `POST /sales/held-bills/{id}/finalise` | 200 finalised `SaleInvoiceOut`; refresh held and invoices; auto print runs when enabled | Uses `window.prompt` for cash amount; client forces cash equal to bill total; sends no supervisor credentials (optional, so the bill finalises without approval) |
| Discard | `DELETE /sales/held-bills/{id}` | 204; list refreshes | 422 "Finalised invoices cannot be changed." if not held; 404 if missing |

### 4.3 Tab: Invoices

Table of finalised invoices (`GET /sales/invoices`): invoice number,
customer (or "Walk-in"), date, status, total, and a "Reprint" button that
calls `POST /sales/invoices/{id}/print` to create a new print attempt. No
invoice detail view or PDF export exists. `[TODO / UNCLEAR IN CODE]`

### 4.4 Tab: H1 register

Read-only table (`GET /sales/h1-register`): invoice, date, medicine, batch,
qty, prescriber and reg no. for finalised lines with `schedule == "H1"`.
No date filter controls are shown, though the API accepts `from_date` and
`to_date`.

### 4.5 Tab: Returns

**Purpose:** Post a credit note against a finalised invoice.

**Fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Invoice | select | yes | Options from `invoices`; server: invoice exists, `status == "finalised"`, return date not before sale date | empty |
| Line | select | yes | Options from selected invoice lines; server: line belongs to invoice; quantity <= remaining unreturned quantity | empty |
| Quantity | number min 1 | yes | Whole number >= 1 and <= remaining on line | empty |
| Refund mode | select | yes | UI options `cash`, `upi`, `card`, `credit`; server also allows `bank`, `cheque`, `other`. `credit` needs invoice `customer_id` | cash |
| Reason | text | yes | 1 to 200 chars | empty |
| Refund reference | text | no | Max 60 chars | empty |
| Restock (checkbox) | checkbox | no (default on) | `restock=true` posts `sale_return` ledger movement; false keeps stock unchanged | true |

**Actions**

| Action | Endpoint | Success | Errors |
|---|---|---|---|
| Post return | `POST /sales/returns` | 201 `SaleReturnOut`; return list refreshes | 403 needs `sales.cancel_or_refund` (Pharmacist/Manager/Owner have it; Cashier does not); 422 validation |

Other rules: credit note number from `credit_note` series; full-line return
uses the exact line totals, partial returns apportion pro rata to the line;
credit refund posts a negative `customer_ledger` entry.

---

## 5. Customers

**Component:** `frontend/src/Customers.tsx`.
**Route URL:** none (`activeModule === "customers"`).
**Access:** Header requires `sales.bill`. Backend `/customers` endpoints use
`CurrentUser` for reads and `sales.bill` for creates/edits/payments.

### 5.1 Tab: Customers

**Fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Name | text | yes | Server stripped, 1 to 120 chars | empty |
| Phone | text | yes | Client `required`; server 1 to 30 chars and pattern `^[0-9+\-\s()]{3,30}$`; case-insensitive duplicate phone -> 422 "A customer with this phone already exists." | empty |
| Credit limit (₹) | number min 0 step 0.01 | no | Converted to paise; server integer >= 0 | empty (0) |
| Search name or phone | text | no | Client sends `search`; server matches `lower(name)` or `lower(phone)` LIKE | empty |

**Actions**

| Action | Endpoint | Success | Errors |
|---|---|---|---|
| Create customer | `POST /customers` | 201 `CustomerOut`; list refreshes | 422 duplicate phone or invalid phone; 403 missing `sales.bill` |
| Toggle Active/Inactive | `PATCH /customers/{id}` with `{is_active}` | 200 customer; list refreshes | 404 missing; 403 |
| Open collections for customer | click customer name | Selects customer, switches to Collections | — |

### 5.2 Tab: Collections

**Purpose:** Record a payment from a customer against dues and view the
customer credit ledger.

**Fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Customer | select | yes | Server customer exists | empty |
| Amount (₹) | number min 0.01 step 0.01 | yes | Server amount >= 1 paise; cannot exceed current balance ("Payment is more than the customer dues of X paise.") | empty |
| Received on | date | yes | Server `date` | today |
| Mode | select | yes | UI: cash, upi, card, bank, cheque; server also accepts `other` | cash |
| Reference | text | no | Max 60 chars | empty |
| Note | text | no | Max 200 chars | empty |

**Actions**

| Action | Endpoint | Success | Errors |
|---|---|---|---|
| Record collection | `POST /customers/{id}/payments` | 201 `CustomerPaymentOut`; customer list, ageing and ledger refresh | 422 overpayment/invalid mode; 404 customer; 403 |
| Load ledger | `GET /customers/{id}/ledger?limit=100` | 200 list shown as Date / Type / Amount / Balance / Note | 404 customer |
| Load ageing | `GET /customers/ageing` | 200 list | — |

### 5.3 Tab: Ageing

Read-only table from `GET /customers/ageing`: customer, outstanding, current
(<=30 days), 31–60, 61–90, over 90. Credits (negative ledger entries) reduce
the oldest invoice first (`domain/customers.py:customer_ageing`).

---

## 6. Cash

**Component:** `frontend/src/Cash.tsx`.
**Route URL:** none (`activeModule === "cash"`).
**Access:** Header requires `sales.bill`; backend `ShiftUser` uses
`sales.bill` for writes.

### Purpose and flow

- With no open shift: show "Open cash shift" form.
- With an open shift: show totals, "Expense or withdrawal" form, movement
  table, and "Close shift" panel. The expected cash is hidden while the shift
  is open; it is shown only after close.
- "Recent shifts" table lists all shifts with expected, counted and
  difference for closed ones.

### Fields

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Counter | text | yes | Server stripped 1 to 40 chars; cannot open a second open shift on the same counter | "Main" |
| Opening float (₹) | number min 0 step 0.01 | no | Server whole number paise >= 0 | empty (0) |
| Type (movement) | select | yes | Server `expense` or `withdrawal` only | expense |
| Amount (₹) | number min 0.01 | yes | Server whole paise >= 1 | empty |
| Reason | text | yes | 1 to 200 chars | empty |
| Reference | text | no | Max 60 chars | empty |
| Counted cash (₹) | number min 0 step 0.01 | yes | Server whole paise >= 0 | empty |
| Closing note | text | conditional | Server optional max 200, but required (non-blank) when counted != expected; otherwise 422 "Closing note is required when the count is different from the expected cash." | empty |

### Expected cash formula (`domain/cash_shifts.py`)

`expected = opening_float + cash_sales - cash_refunds - expenses -
withdrawals`, where cash sales are `sale_payment` rows with mode `cash` whose
`created_at` falls between shift open and close, and cash refunds are
`sale_return` rows with `refund_mode == "cash"` in the same time window.
Expenses/withdrawals come from `cash_movement.shift_id`.

### Actions

| Action | Endpoint | Success | Errors |
|---|---|---|---|
| Load current shift and history | `GET /cash-shifts/current`, `GET /cash-shifts` | 200 shift / list; 404 when no open shift (shown as error text while open form still appears) | 404 "No open shift for this counter." |
| Open shift | `POST /cash-shifts` | 201 `CashShiftOut` | 422 counter already has open shift |
| Load movements | `GET /cash-shifts/{id}/movements` | 200 list | 404 shift |
| Record movement | `POST /cash-shifts/{id}/movements` | 201 `CashMovementOut`; reloads | 422 invalid type/amount or closed shift |
| Close shift | `POST /cash-shifts/{id}/close` | 200 `CashShiftOut` with expected/counted/difference | 422 already closed or missing note for difference |

Note: billing does not require an open shift; cash sales still count toward
the shift if they fall inside its time window.

---

## 7. Purchases

**Component:** `frontend/src/Purchases.tsx`.
**Route URL:** none (`activeModule === "purchases"`).
**Access:** Header requires `purchases.post`. Reads on suppliers/purchases are
open to signed-in users in the backend; writes need `purchases.post`.

### 7.1 Tab: Suppliers

**Fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Supplier name | text | yes | Server stripped 1 to 120; case-insensitive duplicate -> 422 "Supplier already exists." | empty |
| Phone | text | no | Max 30; pattern `^[0-9+\-\s()]{3,30}$` | empty |
| GSTIN | text `maxLength=15` | no | Server strips, uppercases, must match `^[0-9A-Z]{15}$`; error "GSTIN must have 15 letters or digits." | empty |
| Address | text | no | Max 300 chars | empty |

**Supplier payment form**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Supplier | select | yes | Server supplier exists | empty |
| Amount (₹) | number min 0.01 step 0.01 | yes | Server amount >= 1 paise; cannot exceed `supplier_balance` | empty |
| Payment date | date | yes | Server date | today |
| Mode | select | yes | UI: cash, upi, bank, cheque, other; server accepts `cash, bank, upi, cheque, other` | cash |
| Reference | text | no | Max 60 | empty |
| Note | text | no | Max 200 | empty |

**Actions**

| Action | Endpoint | Success | Errors |
|---|---|---|---|
| Create supplier | `POST /suppliers` | 201; list refreshes | 422 duplicate/invalid GSTIN/phone |
| Record payment | `POST /suppliers/{id}/payments` | 201; supplier list and dues refresh | 422 overpayment/invalid mode |
| Toggle Active/Inactive | `PATCH /suppliers/{id}` with `{is_active}` | 200 | 404/403 |

Table shows supplier, GSTIN, balance (invoices minus payments minus returns)
and status.

### 7.2 Tab: Post purchase

**Purpose:** Post a supplier invoice. Each line creates or updates a batch
(match on product + batch number + expiry, case-insensitive) and adds stock
(`purchase` ledger movement for quantity + free quantity).

**Fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Supplier | select | yes | Must exist | empty |
| Supplier invoice | text | yes | Server 1 to 60; duplicate for the same supplier (case-insensitive) -> 422 "This supplier invoice is already posted." | empty |
| Invoice date | date | yes | Server date | today |
| Product (per line) | select | yes | Must exist | empty |
| Batch number (per line) | text | yes | Server 1 to 40 | empty |
| Expiry date (per line) | date | yes | Server date; not rejected when in the past by purchase posting (past-expiry batches become non-sellable because FEFO requires `expiry_date >= sale_date`) | empty |
| MRP ₹ (per line) | number min 0.01 | yes | Converted to paise; server >= 1 | empty |
| Quantity (per line) | number | yes | Server whole >= 1 (`quantity_base`) | empty |
| Free qty (per line) | number | no | Server whole >= 0 | 0 |
| Cost ₹ (per line) | number | yes | Server `purchase_rate_paise` >= 0 | empty |
| GST % (per line) | number | yes | Converted to basis points; server 0 to 10000 | 5 |

Totals per line: `line_total = qty × rate`; `tax = line_total × gst_bp /
10000` (rounded); `total = line_total + tax`; `effective_cost = round((total)
/ (qty + free))`. Batch `purchase_rate_paise` is set to effective cost.

**Actions**

| Action | Endpoint | Success | Errors |
|---|---|---|---|
| Post purchase | `POST /purchases/invoices` | 201 `PurchaseInvoiceOut` (invoice number from `purchase_invoice` series); form resets; invoices, suppliers and dues refresh | 422 duplicate supplier invoice/missing lines/invalid line; 404 missing product or supplier; 403 needs `purchases.post` |

### 7.3 Tab: Invoices

Read-only list of purchase invoices (`GET /purchases/invoices`) with lines.
No detail screen or edit/delete exists. `[TODO / UNCLEAR IN CODE]`

### 7.4 Tab: Returns

**Fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Invoice | select | yes | Must exist | empty |
| Line | select | yes | Server: line belongs to invoice; return qty <= purchased + free - already returned | empty |
| Return date | date | yes | Server date | today |
| Reason | text | yes | 1 to 200 chars | empty |
| Quantity | number | yes | Server whole >= 1 | empty |

**Action:** "Post return" -> `POST /purchases/returns` -> 201
`PurchaseReturnOut` with debit note number (`debit_note` series) and reduced
supplier balance; stock decreases with movement `purchase_return`.

### 7.5 Tab: Dues

Read-only table from `GET /purchases/dues`: supplier, outstanding, current,
31–60, 61–90, over 90. Credits (payments + returns) reduce the oldest invoice
first (`domain/purchases.py:supplier_ageing`). The API accepts `as_of`; the UI
does not show an as-of control.

---

## 8. Inventory

**Component:** `frontend/src/Inventory.tsx`.
**Route URL:** none (`activeModule === "inventory"`).
**Access:** Header shows Inventory when the user has `stock.adjust` OR
`catalogue.manage`. Backend: create count and counts need `catalogue.manage`;
review needs `catalogue.manage`; reconcile needs `stock.adjust` plus value
limit.

### 8.1 Rack count panel

**Flow:** Enter rack and optional note, click "Create count". The backend
collects every batch whose `rack` matches (case-insensitive) and creates a
`draft` count with system quantities. Click "Save counts" to store counted
quantities and differences. Click "Review" to move to `reviewed`. Click
"Reconcile" to post stock adjustments for every differing batch and move to
`reconciled`.

**Fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Rack | text | yes | Server 1 to 40; error "No batches are assigned to this rack." when no batch matches | empty |
| Note | text | no | Max 200 | empty |
| Counted quantity per line | number min 0 | yes when saving | Server whole >= 0; only allowed while status is `draft` | System quantity prefilled |

**Actions**

| Action | Endpoint | Success | Errors |
|---|---|---|---|
| Create count | `POST /stock/counts` | 201 `StockCountOut`; selects count, loads values | 422 no batches for rack; 403 needs `catalogue.manage` |
| Save counts | `PUT /stock/counts/{id}/counts` | 200 updated count | 422 draft-only or line not in count/empty lines |
| Review | `POST /stock/counts/{id}/review` | 200 status `reviewed`; requires every line counted | UI bug: button enabled only when status is `"counted"`, which never exists. Backend requires `draft`. The UI Review step cannot be reached. `[TODO / UNCLEAR IN CODE]` |
| Reconcile | `POST /stock/counts/{id}/reconcile` | 200 status `reconciled`; `adjustment_in`/`adjustment_out` ledger rows | 422 not reviewed; 403 needs `stock.adjust`; adjustment value > 50,000 paise needs Owner |

### 8.2 Batch recall panel

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Search batch number | text | yes | Server non-empty, max 40; case-insensitive LIKE match | empty |

**Action:** "Recall batch" -> `GET /stock/recall?batch_no=...` -> 200 with
matching batches, purchase lines and finalised sale lines. Results show
batches, purchases and affected sales (invoice and customer or "Walk-in").
Any signed-in user can read recall.

---

## 9. Catalogue

**Component:** `frontend/src/Catalogue.tsx`.
**Route URL:** none (`activeModule === "catalogue"`).
**Access:** Header and writes need `catalogue.manage`.

### 9.1 Tab: Products

**Flow:** Click "Add product" to open the form. On submit the client first
calls `GET /catalogue/products/duplicate-check?name=`; if similar active
products exist it stops with "Possible duplicate: ...". Otherwise it calls
`POST /catalogue/products`.

**Product form fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Product name | text | yes | Server stripped 1 to 200 | empty |
| Type | select | yes | `medicine` or `other` | medicine |
| Manufacturer | select | no | If set, manufacturer must exist | None (empty) |
| Base unit | text | yes | Server 1 to 20 | "tablet" |
| HSN code | text | no in UI | Server optional for `other`, required for `medicine`, digits only 4 to 8 (`^[0-9]{4,8}$`) | empty |
| GST rate % | number min 0 step 0.01 | yes | Converted to basis points (×100); server 0 to 100%; rate must have an active `tax_rate` row today | 5 |
| Schedule | select | no in UI | UI options None, H, H1, X (server also accepts OTC); medicine requires OTC/H/H1/X; `other` must not have a schedule | None |
| Salt | select | no in UI | Medicine requires at least one salt; UI adds at most one; salt must exist; duplicate salt rejected | None |
| Salt strength | text | yes when salt chosen | Server 1 to 40 chars | empty |
| Pack unit | text | no | Server 1 to 30; unique name per product | "strip" |
| Units per pack | number min 1 | no | Server whole > 0 | 10 |
| Barcode | text | no | Server max 40; unique across all pack units (case-insensitive) | empty |

**Other product tab controls**

- "New manufacturer" input + Add -> `POST /catalogue/manufacturers` (1 to 120,
  duplicate 422).
- "New salt" input + Add -> `POST /catalogue/salts` (1 to 120, duplicate 422).
- "Search products" input -> reloads `GET /catalogue/products?search=`.
- Status button on each row toggles `is_active` with
  `PATCH /catalogue/products/{id}`.

Gap: the UI form allows one salt and one pack unit at creation; the API
accepts lists. More salts and pack units can only be added by API (pack units
have endpoints; salts are replaced via `PATCH /catalogue/products/{id}`).
`[TODO / UNCLEAR IN CODE]`

### 9.2 Tab: Opening stock

**Fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Product | select | yes | Must exist | empty |
| Batch number | text | yes | Server 1 to 40 | empty |
| Expiry date | date | yes | Server date | empty |
| MRP (₹) | number min 0.01 step 0.01 | yes | Server `mrp_paise >= 1` | empty |
| Cost (₹) | number min 0 step 0.01 | no | Server `purchase_rate_paise >= 0` | empty (0) |
| Opening quantity (base units) | number min 0 | yes | Server >= 0; if > 0 caller also needs `stock.adjust` | empty |
| Rack | text | no | Max 20 | empty |

**Action:** "Create opening batch" -> `POST /stock/batches` -> 201
`BatchOut`. Duplicate product + batch number + expiry (case-insensitive):
422 "This product already has a batch with this number and expiry." Opening
quantity adds an `opening` ledger row. Caller needs `catalogue.manage`;
opening quantity > 0 additionally needs `stock.adjust`.

### 9.3 Tab: Batches

- Search batch or product (`search` query).
- Table shows product/batch, expiry, stock (with "Quarantined" label), MRP
  input, rack input, Quarantine/Release button.
- MRP input and rack input save on blur with
  `PATCH /stock/batches/{id}` (needs `catalogue.manage`). MRP must be >= 1
  paise; rack max 20.
- Quarantine/Release uses `window.prompt` for reason/note.
  `POST /stock/batches/{id}/quarantine` body `{reason}` (1 to 200) and
  `POST /stock/batches/{id}/release` body `{note}` (optional max 200). Both
  need `stock.adjust`. Errors: "Batch is already quarantined." /
  "Batch is not quarantined."
- **Stock adjustment form fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Batch | select | yes | Must exist | empty |
| Quantity +/- | number (integer, positive or negative) | yes | Server whole number; non-zero; cannot take stock below zero | empty |
| Reason code | select | yes | UI options `count_difference`, `damage`, `breakage`, `expiry`, `other`; backend accepts only `damage`, `expiry_writeoff`, `theft`, `count_correction`, `other` (`domain/stock.py:ADJUSTMENT_REASON_CODES`). **Mismatch**: UI values `count_difference`, `breakage`, `expiry` return 422. `[TODO / UNCLEAR IN CODE]` | count_difference |
| Reason | text | yes | Server 1 to 200 | empty |

Adjustment action: "Post adjustment" -> `POST /stock/adjustments` -> 201
`LedgerOut`. Movement type is `adjustment_in` for positive delta,
`adjustment_out` for negative. Value = `|delta| × batch.purchase_rate_paise`;
value > 50,000 paise needs Owner (`admin.users_licence_restore`). Caller needs
`stock.adjust`.

### 9.4 Tab: Stock ledger

Read-only table from `GET /stock/ledger?limit=100`: time, product/batch, type,
change, balance, reason. No filters in UI (API supports `product_id`,
`batch_id`, `limit`).

---

## 10. Reports

**Component:** `frontend/src/Reports.tsx`.
**Route URL:** none (`activeModule === "reports"`).
**Access:** Header always shown (any signed-in user). Profit and Stock
valuation tabs are shown only when the user has
`reports.view_cost_and_profit`; backend enforces the same on both JSON and
export endpoints.

### Fields and filters

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| From | date | no | Server `from_date`; reversed range gives 422 "from_date must be on or before to_date." | empty |
| To | date | no | Server `to_date` | empty |

### Tabs and endpoints

| Tab | Endpoint | Extra access | Extra API filters |
|---|---|---|---|
| Sales | `GET /reports/sales-summary` | Auth | `user_id` (not in UI) |
| Purchases | `GET /reports/purchases-summary` | Auth | `supplier_id` (not in UI) |
| GST | `GET /reports/gst-summary` | Auth | — |
| Profit | `GET /reports/profit` | Cost | — |
| Stock valuation | `GET /reports/stock-valuation` | Cost | `as_of` (UI calls without dates) |
| Staff sales | `GET /reports/staff-sales` | Auth | — |

### Export buttons

"Export CSV", "Export Excel", "Export PDF" call
`GET /reports/{report_name}/export?format=csv|xlsx|pdf` with current date
filters. The response is a file download named
`{report_name}-{YYYYMMDD-HHMMSS}.{format}`. Cost reports need Cost permission.
Unknown report name -> 404. In the desktop app the file is saved through the
pywebview bridge `window.pywebview.api.save_file` (`desktop/main.py:NativeApi`),
which opens a save dialog; the Reports screen shows the saved path. In a
browser preview the download uses a normal link download. Note: the UI uses
the same `filters` for valuation, so date filters are sent but the endpoint
ignores them except `as_of`.

---

## 11. Users (Administration)

**Component:** `frontend/src/Admin.tsx`.
**Route URL:** none (`activeModule === "admin"`).
**Access:** Header requires `admin.users_licence_restore`. Backend `/users`,
`/roles`, `/audit` require the same permission.

### 11.1 Tab: Staff

**Fields (Add staff form)**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Full name | text | yes | Server stripped non-empty, max 100 | empty |
| Username | text | yes | Server 3 to 50, pattern `^[a-z0-9][a-z0-9._-]{2,49}$` after lowercase; duplicate -> 409 "This username is already in use." | empty |
| Password | password | yes | Server 8 to 200 chars | empty |
| Role | select | yes | UI lists loaded roles or defaults Owner/Manager/Pharmacist/Cashier/Inventory; server rejects unknown role with 422 | Cashier |
| Must change password (checkbox) | checkbox | no | Stored on user; not enforced by any UI flow `[TODO / UNCLEAR IN CODE]` | true |

**Staff table actions**

| Action | Endpoint | Success | Errors |
|---|---|---|---|
| Create user | `POST /users` | 201 `UserOut`; form closes; list refreshes | 409 duplicate username; 422 invalid fields/unknown role; 403 |
| Change role | `PATCH /users/{id}` `{role}` | 200 | 422 would remove the last active Owner; unknown role |
| Disable/Enable | `PATCH /users/{id}` `{is_active}` | 200; disabling revokes sessions | 422 last active Owner |
| Reset password | `POST /users/{id}/reset-password` `{new_password}` (window.prompt) | 200; sets `must_change_password=true`, clears lock, revokes sessions | 422 password < 8; 404 |
| Unlock (shown only when `locked_until` is set) | `POST /users/{id}/unlock` | 200 clears failed count and lock | 404 |

### 11.2 Tab: Roles

Each role card shows the nine permission checkboxes. Toggling a checkbox calls
`PUT /roles/{id}/permissions` with the full permission list. Success reloads
roles. Errors: 422 unknown permission or removing
`admin.users_licence_restore` from the Owner role; 404 missing role. No
create-role or delete-role UI/API exists. `[TODO / UNCLEAR IN CODE]`

### 11.3 Tab: Audit

On load calls `GET /audit?limit=50` and `GET /audit/verify`. Shows a green
"Audit chain verified: N entries" banner or red "Audit chain broken at
sequence N", then a table of sequence, time, user (or "System"), action,
summary. No filters or pagination. Read-only.

---

## 12. Settings

**Component:** `frontend/src/Settings.tsx`.
**Route URL:** none (`activeModule === "settings"`).
**Access:** Header requires `admin.users_licence_restore`; edit controls also
disabled when `isAdmin` is false. Backend `GET /settings` needs any signed-in
user; `PUT /settings/{group}` needs `admin.users_licence_restore`.

**Purpose and flow:** Choose one of six groups in the left list
(`shop_profile`, `gst`, `drug_licences`, `invoice_layout`, `printers`,
`backup_targets`), edit the generated fields, click "Save settings". Success
reloads the saved group. Every save writes an audit entry with changed field
names only. The `printers` group uses the dedicated
`frontend/src/PrinterSettings.tsx` panel instead of generated fields: it lists
Windows queues (`GET /printer/queues`), saves through `PUT /printer/settings`,
shows `GET /printer/status`, runs `POST /printer/test`, and lists
`GET /printer/jobs`. See `docs/PRINTER_SETUP.md`.

### Fields (validated in `backend/app/domain/shop_settings.py`; extra fields
are forbidden by Pydantic `extra="forbid"`)

| Group / Field Name | UI Type | Mandatory? | Validation Rules (Server) | Default |
|---|---|---|---|---|
| shop_profile.shop_name | text | no | max 120 | "" |
| shop_profile.address_line1 | text | no | max 150 | "" |
| shop_profile.address_line2 | text | no | max 150 | "" |
| shop_profile.city | text | no | max 80 | "" |
| shop_profile.state | text | no | max 80 | "" |
| shop_profile.pincode | text | no | empty or exactly 6 digits | "" |
| shop_profile.phone | text | no | max 20 | "" |
| shop_profile.email | text | no | max 120; if set must have local part and domain with a dot | "" |
| gst.gstin | text | no | max 15; uppercased; regex `^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$` | "" |
| drug_licences.retail_licence_number | text | no | max 40 | "" |
| drug_licences.retail_valid_until | date | no | ISO date or null | null |
| drug_licences.wholesale_licence_number | text | no | max 40 | "" |
| drug_licences.wholesale_valid_until | date | no | ISO date or null | null |
| invoice_layout.paper_size | select | no | `80mm`, `A4`, `A5` | 80mm |
| invoice_layout.copies | number | no | integer 1 to 3 | 1 |
| invoice_layout.header_note | text | no | max 200 | "" |
| invoice_layout.footer_note | text | no | max 300 | "" |
| invoice_layout.show_gstin | checkbox | no | boolean | true |
| invoice_layout.show_drug_licences | checkbox | no | boolean | true |
| invoice_layout.show_prescriber | checkbox | no | boolean | true |
| invoice_layout.show_batch_expiry | checkbox | no | boolean | true |
| printers.invoice_printer | select (Windows queue; API text) | no | max 120; validated against the queue before each print | "" |
| printers.report_printer | text (not in printer panel) | no | max 120 | "" |
| printers.label_printer | text (not in printer panel) | no | max 120 | "" |
| printers.paper_width_mm | number | no | 58 to 112 | 80 |
| printers.chars_per_line | number | no | 24 to 64 | 48 |
| printers.auto_print | checkbox | no | boolean | true |
| printers.copies | number | no | 1 to 5 | 1 |
| printers.cutter_enabled | checkbox | no | boolean | false |
| printers.cut_mode | select | no | `partial`, `full` | partial |
| printers.code_page | select | no | `cp437`, `cp850`, `cp858`, `cp1252` | cp437 |
| printers.feed_lines | number | no | 0 to 10 | 3 |
| backup_targets.local_folder | text | no | max 260 | "" |
| backup_targets.usb_folder | text | no | max 260 | "" |
| backup_targets.cloud_folder | text | no | max 260 | "" |

Note: `cloud_folder` is stored and shown in "Backup readiness" but
`_copy_to_targets` in `backend/app/domain/backups.py` copies only to
`local_folder` and `usb_folder`. `[TODO / UNCLEAR IN CODE]`

**Actions:** Save -> `PUT /settings/{group}` -> 200 saved group JSON. Errors:
422 validation with message "Invalid {group} setting {field}: {msg}".

---

## 13. Rates (Configuration)

**Component:** `frontend/src/Configuration.tsx`.
**Route URL:** none (`activeModule === "configuration"`).
**Access:** Header requires `admin.users_licence_restore`; all edits require
the same permission in the backend (reads need only Auth).

### 13.1 Tab: GST rates

**Fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Name | text | yes | 1 to 60 chars | empty |
| Rate % | number min 0 step 0.01 | yes | Converted to basis points; server whole basis points 0 to 10000; periods for same rate cannot overlap; end not before start | empty |
| Effective from | date | yes | Server date | today |
| Effective to | date | no | Server date or null | empty |

**Action:** "Add rate" -> `POST /catalogue/tax-rates` -> 201. The "Close"
button on an open row calls `PATCH /catalogue/tax-rates/{id}` with
`effective_to` = today. Rate value and start date can never change.

### 13.2 Tab: Number series

**Fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Document | select | yes | UI options: `sale`, `purchase`, `sale_return`, `purchase_return`. Backend accepts any lowercase code matching `^[a-z][a-z0-9_]{1,29}$`, but posting uses `sales_invoice`, `purchase_invoice`, `credit_note`, `debit_note`. **Mismatch**: UI-created series do not match posting codes; posting auto-creates the real series with defaults. `[TODO / UNCLEAR IN CODE]` | sale |
| Prefix | text | no | Max 20 | empty |
| Next number | number min 1 | yes | Whole >= 1 | 1 |
| Width | number min 1 max 10 | yes | Whole 1 to 10 | 4 |
| Financial year | not in form | — | Server uses current Indian FY (e.g. `2026-27`); unique per doc type + FY | computed |

**Action:** "Add series" -> `POST /catalogue/number-series` -> 201 (422 if
series for that doc type and FY exists). The table has an inline update for
next number via `PATCH /catalogue/number-series/{id}`; the backend rejects
moving `next_number` backwards with 422 "Next number cannot move backwards."

---

## 14. System

**Component:** `frontend/src/System.tsx`, with `Backups.tsx`, `Licence.tsx`,
`Diagnostics.tsx`.
**Route URL:** none (`activeModule === "system"`).
**Access:** Header requires `admin.users_licence_restore`. App passes
`isAdmin={true}` because only admins reach this screen. Backend: `/backups*`,
`/system/*`, `/jobs/run` need Admin; `/licence` needs Auth; `/licence/activate`
and `/updates/verify` need Admin.

### 14.1 Tab: System health

Read-only cards from `GET /health`: application name, version, API status,
database status. `/health` is public. Returns 503 when the SQLCipher check or
`alembic_version` read fails.

### 14.2 Tab: Expiry alerts

Client-side calculation on all batches (`GET /stock/batches`): groups batches
with `qty_on_hand > 0` into Expired, Next 30 days, 31–60 days, 61–90 days
using browser dates. No API call to `/alerts` here.

### 14.3 Tab: Backup readiness

Shows `backup_targets.local_folder`, `usb_folder`, `cloud_folder` from
settings, or "Not configured".

### 14.4 Tab: Printer readiness

Shows `printers.invoice_printer`, `report_printer`, `label_printer`, or "Not
configured". No print action exists in code. `[TODO / UNCLEAR IN CODE]`

### 14.5 Tab: First-run setup

Client-side checklist from loaded users, settings and batches: Owner account
exists, shop name set, GST details (GSTIN) set, invoice printer set, backup
target has local or USB folder. Shows "Ready" or "Needs setup".

### 14.6 Tab: Backup and restore (`Backups.tsx`)

**Create backup fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Backup passphrase | password | no | Client `minLength=8`; server: if supplied, at least 8 chars; empty uses app-managed passphrase (`backup.key`, DPAPI-wrapped) | empty |

**Restore fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Backup on this computer | select | conditional | Filled from `GET /backups` | latest backup |
| Or file path | text | conditional | Server checks file exists ("Backup file not found at that path.") | empty |
| Backup passphrase | password | yes | Verified against backup file; wrong passphrase or damage -> 422 | empty |

**Actions**

| Action | Endpoint | Success | Errors / notes |
|---|---|---|---|
| Load backups | `GET /backups` | 200 list; table shows file, created, size, label, revision, stock value, copied-to | — |
| Create backup now | `POST /backups` | 201 `BackupOut`; green message "Backup created: ..." | 422 passphrase < 8, no database, integrity failure |
| Show app passphrase | `GET /backups/passphrase` | 200 `{passphrase}` shown; warning text to store it off the PC | — |
| Restore database | `POST /backups/restore` (confirm dialog first) | 200 message plus safety copy name; backend checks passphrase, integrity, schema revision, keeps `safety-before-restore-*.mdb`, swaps database; UI asks for reload | 422 wrong passphrase/damage/schema mismatch; 404 file |
| Use for restore | none | Selects row in restore form | — |
| Delete | `DELETE /backups/{file_name}` (confirm dialog) | 204; list refreshes | 422 invalid name; 404 missing |

Other rules: backup files are named `medistore-YYYYMMDD-HHMMSS.mdb` in
`<data_dir>/backups/` with a `.json` sidecar. Maximum 30 backups kept
(`MAX_BACKUPS_KEPT = 30`); older ones are pruned. Copies go to configured
`local_folder` and `usb_folder`.

### 14.7 Tab: Licence and updates (`Licence.tsx`)

**Status cards** from `GET /licence`: message banner, status, licensee,
licence id, expires, days left (or trial days left), trial ends, machine code.
Status values: `trial`, `active`, `expired`, `trial_expired`, `invalid`,
`invalid_machine`. Note text: "Shop data is never locked. Licence status is
for the owner's records."

**Fields**

| Field Name | UI Type | Mandatory? | Validation Rules (Client + Server) | Default / Source |
|---|---|---|---|---|
| Licence file text | textarea | yes | Server verifies Ed25519 signature with `licence_public_key_hex` (prefix `MDS1`), payload fields, version 1, expiry >= issue date, machine code match if set, not expired | empty |
| Update package text | textarea | yes | Server verifies signature with `update_public_key_hex` (prefix `MDU1`) and payload fields | empty |

**Actions**

| Action | Endpoint | Success | Errors / notes |
|---|---|---|---|
| Load licence | `GET /licence` | 200 `LicenceOut` | Auth errors |
| Activate licence | `POST /licence/activate` | 200 updated status; green "Licence activated for this computer."; audit `licence.activated` | 422 invalid signature/fields/wrong machine/expired; 403 non-admin |
| Verify update package | `POST /updates/verify` | 200 `UpdateOut` showing version, newer/same-or-older, current version, release date, notes, SHA-256; audit `update.verified` | 422 invalid signature/missing fields; 403 non-admin. Verification only; no install action exists. `[TODO / UNCLEAR IN CODE]` |

### 14.8 Tab: Diagnostics (`Diagnostics.tsx`)

Shows from `GET /system/diagnostics`: integrity banner (database, stock vs
ledger mismatches, audit chain), app version, schema revision, database size,
backup count, audit entries, licence status, latest backup, row counts for
users, roles, products, batches, suppliers, purchase_invoices, customers,
sale_invoices, cash_shifts, stock_counts, and the audit head hash.

**Actions**

| Action | Endpoint | Success | Errors |
|---|---|---|---|
| Run checks | `POST /jobs/run` `{run_backup:false}` | 200 `JobRunOut`; green message with integrity result, sessions revoked, backup "none" | 403 |
| Run checks and backup | `POST /jobs/run` `{run_backup:true}` | 200 with backup file name; reloads diagnostics | 403 |

---

## 15. Cross-screen gaps summary

- No URL routing, browser history, or deep links; every screen is local state
  in `App.tsx`.
- No user self-service password change despite `must_change_password`.
- Billing UI `credit` payment mode mismatch; Catalogue UI reason-code
  mismatch; Inventory Review status mismatch; Rates document-type mismatch.
- No invoice PDF export, no barcode scan integration in Billing, no report
  date-staff/supplier filter controls, no role creation, no update installer
  action.
