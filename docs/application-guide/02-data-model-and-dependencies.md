# Data Model and Dependencies

This file is based on `backend/app/db/models.py`,
`backend/migrations/versions/*.py`, and the domain services that write these
tables. All money is stored as integer paise. All timestamps are UTC
(`UTCDateTime` stores naive UTC and returns aware UTC). IDs are UUIDv7 by
default. UUID values are stored in SQLite as 32-character hex strings.

## 1. Entity-relationship diagram

Mermaid ER diagram of all tables. `app_meta` has no relationships and no ORM
model (created in `20261218_0001_initial_app_meta.py`, unused by code).

```mermaid
erDiagram
    ROLE ||--o{ USER : "role_id (RESTRICT)"
    ROLE ||--o{ ROLE_PERMISSION : "role_id (CASCADE)"
    PERMISSION ||--o{ ROLE_PERMISSION : "permission_code (CASCADE)"
    USER ||--o{ USER_SESSION : "user_id (CASCADE)"
    USER |o--o{ AUDIT_LOG : "user_id (SET NULL)"
    USER |o--o{ SETTING : "updated_by (SET NULL)"
    MANUFACTURER |o--o{ PRODUCT : "manufacturer_id (RESTRICT)"
    PRODUCT ||--o{ PRODUCT_COMPOSITION : "product_id (CASCADE)"
    SALT ||--o{ PRODUCT_COMPOSITION : "salt_id (RESTRICT)"
    PRODUCT ||--o{ PACK_UNIT : "product_id (CASCADE)"
    PRODUCT ||--o{ BATCH : "product_id (RESTRICT)"
    PRODUCT ||--o{ STOCK_LEDGER : "product_id (RESTRICT)"
    BATCH ||--o{ STOCK_LEDGER : "batch_id (RESTRICT)"
    USER |o--o{ STOCK_LEDGER : "created_by (SET NULL)"
    SUPPLIER ||--o{ PURCHASE_INVOICE : "supplier_id (RESTRICT)"
    SUPPLIER ||--o{ SUPPLIER_PAYMENT : "supplier_id (RESTRICT)"
    SUPPLIER ||--o{ PURCHASE_RETURN : "supplier_id (RESTRICT)"
    PURCHASE_INVOICE ||--o{ PURCHASE_INVOICE_LINE : "invoice_id (CASCADE)"
    PRODUCT ||--o{ PURCHASE_INVOICE_LINE : "product_id (RESTRICT)"
    BATCH ||--o{ PURCHASE_INVOICE_LINE : "batch_id (RESTRICT)"
    PURCHASE_INVOICE ||--o{ PURCHASE_RETURN : "invoice_id (RESTRICT)"
    PURCHASE_RETURN ||--o{ PURCHASE_RETURN_LINE : "return_id (CASCADE)"
    PURCHASE_INVOICE_LINE ||--o{ PURCHASE_RETURN_LINE : "invoice_line_id (RESTRICT)"
    PRODUCT ||--o{ PURCHASE_RETURN_LINE : "product_id (RESTRICT)"
    BATCH ||--o{ PURCHASE_RETURN_LINE : "batch_id (RESTRICT)"
    SALE_INVOICE ||--o{ SALE_INVOICE_LINE : "invoice_id (CASCADE)"
    PRODUCT ||--o{ SALE_INVOICE_LINE : "product_id (RESTRICT)"
    BATCH ||--o{ SALE_INVOICE_LINE : "batch_id (RESTRICT)"
    SALE_INVOICE ||--o{ SALE_PAYMENT : "invoice_id (CASCADE)"
    SALE_INVOICE ||--o{ SALE_RETURN : "invoice_id (RESTRICT)"
    SALE_RETURN ||--o{ SALE_RETURN_LINE : "return_id (CASCADE)"
    SALE_INVOICE_LINE ||--o{ SALE_RETURN_LINE : "invoice_line_id (RESTRICT)"
    PRODUCT ||--o{ SALE_RETURN_LINE : "product_id (RESTRICT)"
    BATCH ||--o{ SALE_RETURN_LINE : "batch_id (RESTRICT)"
    CUSTOMER ||--o{ CUSTOMER_PAYMENT : "customer_id (RESTRICT)"
    CUSTOMER ||--o{ CUSTOMER_LEDGER : "customer_id (RESTRICT)"
    CUSTOMER |o..o{ SALE_INVOICE : "customer_id (logical, no FK)"
    CASH_SHIFT ||--o{ CASH_MOVEMENT : "shift_id (RESTRICT)"
    STOCK_COUNT ||--o{ STOCK_COUNT_LINE : "count_id (CASCADE)"
    BATCH ||--o{ STOCK_COUNT_LINE : "batch_id (RESTRICT)"
    PRODUCT ||--o{ STOCK_COUNT_LINE : "product_id (RESTRICT)"
    USER |o--o{ SALE_INVOICE : "created_by/finalised_by/supervisor (SET NULL)"
    USER |o--o{ PURCHASE_INVOICE : "created_by (SET NULL)"
    USER |o--o{ SUPPLIER_PAYMENT : "created_by (SET NULL)"
    USER |o--o{ PURCHASE_RETURN : "created_by (SET NULL)"
    USER |o--o{ SALE_RETURN : "created_by (SET NULL)"
    USER |o--o{ CUSTOMER_PAYMENT : "created_by (SET NULL)"
    USER |o--o{ CUSTOMER_LEDGER : "created_by (SET NULL)"
    USER |o--o{ CASH_SHIFT : "opened_by/closed_by (SET NULL)"
    USER |o--o{ CASH_MOVEMENT : "created_by (SET NULL)"
    USER |o--o{ STOCK_COUNT : "created/counted/reviewed/reconciled_by (SET NULL)"

    ROLE {
        uuid id PK
        string name UK
        string description
        bool is_system
        datetime created_at
        datetime updated_at
    }
    PERMISSION {
        string code PK
        string name
        string description
    }
    ROLE_PERMISSION {
        uuid role_id PK, FK
        string permission_code PK, FK
    }
    USER {
        uuid id PK
        string username UK
        string full_name
        string password_hash
        uuid role_id FK
        bool is_active
        bool must_change_password
        int failed_login_count
        datetime locked_until
        datetime last_login_at
    }
    USER_SESSION {
        uuid id PK
        uuid user_id FK
        string token_hash UK
        datetime created_at
        datetime last_seen_at
        datetime expires_at
        datetime revoked_at
    }
    AUDIT_LOG {
        int seq PK
        uuid id UK
        datetime created_at
        uuid user_id FK
        string username
        string action
        string entity_type
        string entity_id
        string summary
        text detail
        string prev_hash
        string entry_hash UK
    }
    SETTING {
        string key PK
        text value
        datetime updated_at
        uuid updated_by FK
    }
    APP_META {
        string key PK
        text value
    }
    MANUFACTURER {
        uuid id PK
        string name UK
        bool is_active
    }
    SALT {
        uuid id PK
        string name UK
        bool is_active
    }
    TAX_RATE {
        uuid id PK
        string name
        int rate_basis_points
        date effective_from
        date effective_to
    }
    PRODUCT {
        uuid id PK
        string name
        string product_type
        uuid manufacturer_id FK
        string base_unit
        string hsn_code
        string schedule
        int gst_rate_basis_points
        bool is_active
    }
    PRODUCT_COMPOSITION {
        uuid product_id PK, FK
        uuid salt_id PK, FK
        string strength
    }
    PACK_UNIT {
        uuid id PK
        uuid product_id FK
        string name
        int factor
        string barcode UK
    }
    BATCH {
        uuid id PK
        uuid product_id FK
        string batch_no
        date expiry_date
        int mrp_paise
        int purchase_rate_paise
        int qty_on_hand
        string rack
        bool is_quarantined
        string quarantine_reason
        datetime quarantined_at
    }
    STOCK_LEDGER {
        uuid id PK
        uuid product_id FK
        uuid batch_id FK
        string movement_type
        int quantity_delta
        int balance_after
        string reference_type
        string reference_id
        string reason
        uuid created_by FK
        datetime created_at
    }
    NUMBER_SERIES {
        uuid id PK
        string doc_type
        string financial_year
        string prefix
        int next_number
        int width
    }
    SUPPLIER {
        uuid id PK
        string name UK
        string phone
        string gstin
        string address
        bool is_active
    }
    PURCHASE_INVOICE {
        uuid id PK
        string invoice_no UK
        uuid supplier_id FK
        string supplier_invoice_no
        date invoice_date
        int subtotal_paise
        int tax_paise
        int total_paise
        uuid created_by FK
    }
    PURCHASE_INVOICE_LINE {
        uuid id PK
        uuid invoice_id FK
        uuid product_id FK
        uuid batch_id FK
        string batch_no
        date expiry_date
        int quantity_base
        int free_qty_base
        int purchase_rate_paise
        int gst_rate_basis_points
        int line_total_paise
        int tax_amount_paise
        int total_paise
        int effective_cost_paise
    }
    SUPPLIER_PAYMENT {
        uuid id PK
        uuid supplier_id FK
        int amount_paise
        date paid_on
        string mode
        string reference
        string note
        uuid created_by FK
    }
    PURCHASE_RETURN {
        uuid id PK
        string debit_note_no UK
        uuid supplier_id FK
        uuid invoice_id FK
        date return_date
        int total_paise
        string reason
        uuid created_by FK
    }
    PURCHASE_RETURN_LINE {
        uuid id PK
        uuid return_id FK
        uuid invoice_line_id FK
        uuid product_id FK
        uuid batch_id FK
        int quantity_base
        int line_total_paise
        int tax_amount_paise
        int total_paise
    }
    SALE_INVOICE {
        uuid id PK
        string invoice_no
        string financial_year
        string request_key UK
        string status
        uuid customer_id
        date sale_date
        string customer_name
        string customer_phone
        string customer_state
        string prescriber_name
        string prescriber_reg_no
        string prescription_ref
        bool inter_state
        int gross_paise
        int discount_paise
        int taxable_paise
        int tax_paise
        int cgst_paise
        int sgst_paise
        int igst_paise
        int total_paise
        int paid_paise
        uuid supervisor_user_id FK
        string supervisor_username
        uuid created_by FK
        uuid finalised_by FK
        datetime finalised_at
    }
    SALE_INVOICE_LINE {
        uuid id PK
        uuid invoice_id FK
        int position
        uuid product_id FK
        uuid batch_id FK
        string product_name
        string batch_no
        date expiry_date
        string schedule
        string hsn_code
        int quantity_base
        int mrp_paise
        int unit_price_paise
        int discount_paise
        int gst_rate_basis_points
        int gross_paise
        int taxable_paise
        int tax_paise
        int cgst_paise
        int sgst_paise
        int igst_paise
        int total_paise
        string batch_override_reason
    }
    SALE_PAYMENT {
        uuid id PK
        uuid invoice_id FK
        int position
        string mode
        int amount_paise
        string reference
    }
    SALE_RETURN {
        uuid id PK
        string credit_note_no
        string financial_year
        string request_key UK
        uuid invoice_id FK
        date return_date
        string reason
        string refund_mode
        string refund_reference
        int taxable_paise
        int tax_paise
        int cgst_paise
        int sgst_paise
        int igst_paise
        int total_paise
        uuid created_by FK
    }
    SALE_RETURN_LINE {
        uuid id PK
        uuid return_id FK
        int position
        uuid invoice_line_id FK
        uuid product_id FK
        uuid batch_id FK
        int quantity_base
        bool restock
        int gst_rate_basis_points
        int taxable_paise
        int tax_paise
        int cgst_paise
        int sgst_paise
        int igst_paise
        int total_paise
    }
    CUSTOMER {
        uuid id PK
        string name
        string phone UK
        int credit_limit_paise
        bool is_active
    }
    CUSTOMER_PAYMENT {
        uuid id PK
        uuid customer_id FK
        int amount_paise
        date received_on
        string mode
        string reference
        string note
        uuid created_by FK
    }
    CUSTOMER_LEDGER {
        uuid id PK
        uuid customer_id FK
        string entry_type
        date entry_date
        int amount_paise
        int balance_after
        string reference_type
        string reference_id
        string note
        uuid created_by FK
    }
    CASH_SHIFT {
        uuid id PK
        string counter_name
        string status
        int opening_float_paise
        uuid opened_by FK
        datetime opened_at
        uuid closed_by FK
        datetime closed_at
        int expected_cash_paise
        int counted_cash_paise
        int difference_paise
        string closing_note
    }
    CASH_MOVEMENT {
        uuid id PK
        uuid shift_id FK
        string movement_type
        int amount_paise
        datetime happened_at
        string reason
        string reference
        uuid created_by FK
    }
    STOCK_COUNT {
        uuid id PK
        string rack
        string status
        string note
        uuid created_by FK
        uuid counted_by FK
        uuid reviewed_by FK
        uuid reconciled_by FK
    }
    STOCK_COUNT_LINE {
        uuid id PK
        uuid count_id FK
        int position
        uuid batch_id FK
        uuid product_id FK
        int system_qty_base
        int counted_qty_base
        int difference_qty_base
    }
```

## 2. Constraint and invariant summary

The schema itself carries these checks (from `backend/app/db/models.py`):

- `tax_rate.rate_basis_points` between 0 and 10000; unique
  (`rate_basis_points`, `effective_from`).
- `product.gst_rate_basis_points` between 0 and 10000.
- `product_composition` primary key (`product_id`, `salt_id`).
- `pack_unit.factor > 0`; `pack_unit.barcode` is unique when not null.
- `batch`: `mrp_paise > 0`, `purchase_rate_paise >= 0`, `qty_on_hand >= 0`;
  unique (`product_id`, `batch_no`, `expiry_date`).
- `stock_ledger`: `quantity_delta <> 0`, `balance_after >= 0`; append-only by
  convention (no update or delete endpoint).
- `number_series.next_number >= 1`, `width` 1 to 10; unique
  (`doc_type`, `financial_year`).
- `purchase_invoice`: unique (`supplier_id`, `supplier_invoice_no`);
  `invoice_no` unique.
- `purchase_invoice_line`: `quantity_base > 0`, `free_qty_base >= 0`,
  `purchase_rate_paise >= 0`.
- `supplier_payment.amount_paise > 0`.
- `purchase_return_line.quantity_base > 0`.
- `sale_invoice`: non-negative money columns; `status IN ('held','finalised')`;
  unique (`financial_year`, `invoice_no`); `request_key` unique.
- `sale_invoice_line`: positive quantity and MRP, non-negative price and
  discount, discount not above gross, GST rate 0 to 10000.
- `sale_payment.amount_paise > 0`.
- `sale_return`: non-negative money columns; unique (`financial_year`,
  `credit_note_no`); `request_key` unique.
- `sale_return_line.quantity_base > 0`; GST rate 0 to 10000.
- `customer.credit_limit_paise >= 0`; `phone` unique.
- `customer_payment.amount_paise > 0`.
- `customer_ledger`: `amount_paise <> 0`, `balance_after >= 0`,
  `entry_type IN ('sale','collection','return')`.
- `cash_shift`: `opening_float_paise >= 0`, `counted_cash_paise` null or
  `>= 0`, `status IN ('open','closed')`.
- `cash_movement.amount_paise > 0`,
  `movement_type IN ('expense','withdrawal')`.
- `stock_count.status IN ('draft','reviewed','reconciled')`.
- `stock_count_line`: non-negative system/counted quantities; unique
  (`count_id`, `batch_id`).

Rules enforced only in the domain layer (not by database constraints):

- A product rate must have an active row in `tax_rate` for today
  (`ensure_active_rate` in `app/domain/catalogue.py`, `app/domain/tax_rates.py`).
- Medicine products need a schedule (`OTC`, `H`, `H1`, `X`), an HSN of 4 to 8
  digits, and at least one salt. `other` products cannot have a schedule or
  salts (`_validate_product_rules`).
- Duplicate checks are case-insensitive in the domain (`manufacturer.name`,
  `salt.name`, `supplier.name`, `batch.batch_no`, `customer.phone`,
  `user.username`, `supplier_invoice_no`).
- `sale_invoice.customer_id` has no database foreign key; it is validated in
  `_resolve_customer` when a customer id is supplied.
  `[TODO / UNCLEAR IN CODE]` (no FK constraint).
- `stock_ledger` rows and `customer_ledger` rows are never edited or deleted by
  any API.
- `app_meta` exists in migration `0001_initial` but no model or service uses it.
  `[TODO / UNCLEAR IN CODE]`

## 3. Independent (root / master) objects

These records can be created first, or need only seeded system data:

| Object | Table | Creation route | Notes |
|---|---|---|---|
| Permission | `permission` | Seeded by `seed_default_roles` on startup | 9 fixed codes in `app/domain/permissions.py` |
| Role | `role` | Seeded on startup | Owner, Manager, Pharmacist, Cashier, Inventory |
| User (first Owner) | `user` | `POST /setup/owner` | Requires seeded roles; only allowed when `user` table is empty |
| Other users | `user` | `POST /users` | Requires Owner role and an admin-permission caller |
| Setting | `setting` | `PUT /settings/{group}` | Groups: `shop_profile`, `gst`, `drug_licences`, `invoice_layout`, `printers`, `backup_targets` |
| Manufacturer | `manufacturer` | `POST /catalogue/manufacturers` | Needs `catalogue.manage` |
| Salt | `salt` | `POST /catalogue/salts` | Needs `catalogue.manage` |
| Tax rate | `tax_rate` | `POST /catalogue/tax-rates` | Needs Owner permission; must exist before products use that rate today |
| Number series | `number_series` | `POST /catalogue/number-series` | Needs Owner; posting also auto-creates a series if missing |
| Supplier | `supplier` | `POST /suppliers` | Needs `purchases.post` |
| Customer | `customer` | `POST /customers` | Needs `sales.bill` |
| Cash shift | `cash_shift` | `POST /cash-shifts` | Needs `sales.bill`; must be opened before counter work |
| Stock count | `stock_count` | `POST /stock/counts` | Requires batches assigned to the rack |
| Audit log, user session | `audit_log`, `user_session` | Written by login/setup and every audited action | No direct create endpoint |

## 4. Dependent (child / transactional) objects

| Object | Table | Depends on | Delete action on parent | Other actions |
|---|---|---|---|---|
| User session | `user_session` | `user` | `CASCADE` | `SET NULL` on actor columns elsewhere |
| Audit log | `audit_log` | optional `user` | `SET NULL` (`user_id`) | append-only chain; never deleted by API |
| Product | `product` | optional `manufacturer`; logically active `tax_rate` | `RESTRICT` from manufacturer | no product delete API |
| Product composition | `product_composition` | `product`, `salt` | `CASCADE` on product, `RESTRICT` on salt | replaced by `PATCH /catalogue/products/{id}` |
| Pack unit | `pack_unit` | `product` | `CASCADE` on product | `DELETE /catalogue/pack-units/{id}` exists |
| Batch | `batch` | `product` | `RESTRICT` | no batch delete API |
| Stock ledger | `stock_ledger` | `product`, `batch`, optional `user` | `RESTRICT` on product/batch, `SET NULL` on user | append-only |
| Purchase invoice | `purchase_invoice` | `supplier`, optional `user` | `RESTRICT` on supplier, `SET NULL` on user | no delete API |
| Purchase invoice line | `purchase_invoice_line` | invoice, product, batch | `CASCADE` on invoice; `RESTRICT` on product/batch | |
| Supplier payment | `supplier_payment` | `supplier`, optional `user` | `RESTRICT` on supplier | no delete API |
| Purchase return | `purchase_return` | `supplier`, `purchase_invoice` | `RESTRICT` on supplier and invoice | no delete API |
| Purchase return line | `purchase_return_line` | return, invoice line, product, batch | `CASCADE` on return; `RESTRICT` on others | |
| Sale invoice (held/finalised) | `sale_invoice` | Logical `customer_id`, optional users, batches via lines | `RESTRICT` from `sale_return.invoice_id` | held bills can be updated and deleted; finalised bills never change |
| Sale invoice line | `sale_invoice_line` | invoice, product, batch | `CASCADE` on invoice; `RESTRICT` on product/batch | |
| Sale payment | `sale_payment` | invoice | `CASCADE` | |
| Sale return | `sale_return` | `sale_invoice`, optional user | `RESTRICT` on invoice | no delete API |
| Sale return line | `sale_return_line` | sale return, invoice line, product, batch | `CASCADE` on return; `RESTRICT` on others | |
| Customer payment | `customer_payment` | `customer`, optional `user` | `RESTRICT` | no delete API |
| Customer ledger | `customer_ledger` | `customer`, optional `user` | `RESTRICT` | append-only |
| Cash movement | `cash_movement` | `cash_shift`, optional `user` | `RESTRICT` | |
| Stock count line | `stock_count_line` | count, batch, product | `CASCADE` on count; `RESTRICT` on batch/product | |

Delete behavior notes:

- The database runs with `PRAGMA foreign_keys = ON` on every connection
  (`backend/app/db/engine.py`), so the `RESTRICT` and `SET NULL` rules are active.
- The application has almost no delete endpoints. Existing deletes are:
  `DELETE /catalogue/pack-units/{id}` (hard delete),
  `DELETE /sales/held-bills/{id}` (only held bills; uses ORM cascade to remove
  lines and payments), and `DELETE /backups/{file_name}` (backup file and
  sidecar, not database rows).
- Because parent rows cannot be deleted through the API, "deleting a parent
  with children" is only reachable by direct SQL or by disabling foreign keys.
  The database then rejects it with a foreign-key error for `RESTRICT`.

## 5. Topological creation order

Follow this order to create a complete working dataset from an empty database.
The order matches the foreign keys and the business rules checked in domain
services.

1. **Start backend.** Lifespan runs Alembic `upgrade head`, opens the encrypted
   DB, and seeds permissions and default roles (`backend/app/main.py`).
2. **Create the first Owner** with `POST /setup/owner` (username, full name,
   password). Only possible when the `user` table is empty.
3. **Sign in** with `POST /auth/login` to get a bearer token.
4. **Set shop settings** (`PUT /settings/{group}`): `shop_profile`, `gst`,
   `drug_licences`, `invoice_layout`, `printers`, `backup_targets`.
5. **Add GST tax rates** (`POST /catalogue/tax-rates`) for every rate a product
   will use, active today. Example: rate `500` (5%) from `2020-01-01` with no
   end date.
6. **Add manufacturers** (`POST /catalogue/manufacturers`) and **salts**
   (`POST /catalogue/salts`), as needed.
7. **Create products** (`POST /catalogue/products`). A medicine needs a
   schedule, HSN code, and at least one salt line. Pack units can be included
   in the same request or added later.
8. **Create staff users** (`POST /users`, Owner permission) and optionally
   adjust role permissions (`PUT /roles/{id}/permissions`).
9. **Create suppliers** (`POST /suppliers`) and **customers**
   (`POST /customers`, for credit sales and collections).
10. **Create batches with stock**:
    - Opening stock: `POST /stock/batches` with `opening_qty_base > 0`
      (needs `catalogue.manage` and `stock.adjust`), or
    - Purchase inward: `POST /purchases/invoices` (needs `purchases.post`;
      creates or reuses batches, sets effective cost, adds stock).
11. **Optional stock controls**: `POST /stock/adjustments`,
    `POST /stock/batches/{id}/quarantine`, `POST /stock/counts` ->
    `PUT /counts/{id}/counts` -> `POST /review` -> `POST /reconcile`.
12. **Open a cash shift** (`POST /cash-shifts`) before counter sales if cash
    shift reporting is needed. Note: billing does not require an open shift.
13. **Create sales**:
    - Held bill: `POST /sales/held-bills`; then update
      (`PUT /sales/held-bills/{id}`), discard (`DELETE`) or finalise
      (`POST /sales/held-bills/{id}/finalise`).
    - Direct finalised bill: `POST /sales/invoices` with at least one line,
      a unique `request_key`, and payments. Needs a product with an in-stock,
      non-expired, non-quarantined batch (or explicit valid batch). Scheduled
      H1/X need a patient name; prescriber details are optional; a Cashier
      can add optional supervisor credentials. Credit sales need a customer with enough
      credit left.
14. **Sale returns** (`POST /sales/returns`, needs `sales.cancel_or_refund`);
    restock true adds stock back to the original batch. Credit refunds need a
    customer on the invoice.
15. **Supplier payments** (`POST /suppliers/{id}/payments`) and
    **purchase returns** (`POST /purchases/returns`) after purchase invoices.
16. **Customer collections** (`POST /customers/{id}/payments`) after credit
    sales exist.
17. **Record cash movements** (`POST /cash-shifts/{id}/movements`) and
    **close the shift** (`POST /cash-shifts/{id}/close`). A non-zero
    difference needs a closing note.
18. **Backups** (`POST /backups`) and **licence activation**
    (`POST /licence/activate`) can be run at any point after sign-in.

The same order is used for the end-to-end QA scripts in
[03-manual-qa-testing-playbook.md](./03-manual-qa-testing-playbook.md).
