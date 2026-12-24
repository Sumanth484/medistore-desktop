# Subscriptions and Entitlements

## 1. Current state (grounded in code)

There is **no subscription billing system** in this repository. A repository
search for `stripe`, `razorpay`, `paddle`, `paypal`, `webhook`, `subscription`,
`checkout`, `tenant`, `prisma`, `postgres`, `mysql`, `mongo`, `docker`
returns no matches in application code. There is:

- No payment gateway integration and no payment credentials.
- No plan/tier catalogue, price, interval, trial-to-paid checkout or billing
  portal.
- No subscription webhook route (a request to any `/webhook` path returns 404).
- No invoice/renewal/dunning/grace-period job.
- No usage quotas or per-plan feature gating.

What exists instead is an **offline licence and trial status** plus
**role-based entitlements**:

- `backend/app/domain/licence.py`: trial and licence state from a signed
  offline token. Status is informational and never blocks data access.
- `backend/app/domain/permissions.py`: five seeded roles with permission codes.
  Permissions control features.
- `backend/app/domain/billing.py`, `backend/app/api/stock.py`,
  `backend/app/api/reports.py`: role-based limits (discounts, adjustment
  approval, cost reports).
- `tools/licence_tool.py`: vendor CLI to generate Ed25519 keys, signed licence
  files and update packages.

`[TODO / UNCLEAR IN CODE]` for anything that looks like a subscription,
webhook, renewal, grace period or plan quota: it is not implemented.

## 2. Entitlement matrix (roles and licence)

### 2.1 Role entitlements (seeded in `backend/app/domain/permissions.py`)

| Feature / limit | Owner | Manager | Pharmacist | Cashier | Inventory | Enforcement file |
|---|---|---|---|---|---|---|
| Counter billing (`sales.bill`) | yes | yes | yes | yes | no | `app/api/billing.py` (`BillUser`) |
| Customers and collections | yes | yes | yes | yes | no | `app/api/customers.py` (`CustomerUser`) |
| Cash shifts | yes | yes | yes | yes | no | `app/api/cash_shifts.py` (`ShiftUser`) |
| Scheduled drugs (`sales.sell_scheduled`) | yes | yes | yes | yes | no | `app/domain/billing.py:_finalise_invoice` |
| Bill discount limit | none | none | 20% (2000 bp) | 10% (1000 bp) | n/a | `app/domain/billing.py:discount_limit_basis_points` |
| Sale returns / credit notes (`sales.cancel_or_refund`) | yes | yes | yes | no | no | `app/api/billing.py` (`RefundUser`) |
| Purchases and suppliers (`purchases.post`) | yes | yes | no | no | yes | `app/api/purchases.py` (`PurchaseUser`) |
| Stock adjustment / opening stock / quarantine / reconcile (`stock.adjust`) | yes | yes | no | no | no | `app/api/stock.py` (`AdjustUser`) |
| Adjustment or count difference above 50,000 paise (₹500) | yes (admin permission) | no unless given admin | no | no | no | `app/api/stock.py:_check_adjustment_approval` |
| Catalogue management (`catalogue.manage`) | yes | yes | yes | no | yes | `app/api/catalogue.py` (`CatalogueUser`) |
| Cost and profit reports (`reports.view_cost_and_profit`) | yes | yes | no | no | no | `app/api/reports.py` (`CostUser`, export check) |
| Admin: users, roles, audit, settings, rates, licence, backups, system (`admin.users_licence_restore`) | yes | no | no | no | no | `app/api/users.py`, `roles.py`, `audit.py`, `settings.py`, `tax_rates.py`, `number_series.py`, `backups.py`, `system.py` |
| Schedule H1/X patient name rule | all roles when selling | same | same | same | n/a | `app/domain/billing.py:_finalise_invoice` |
| Cashier scheduled sale with optional supervisor | n/a | n/a | n/a | optional (another user with `sales.sell_scheduled` and password) | n/a | `app/domain/billing.py:_check_supervisor` |

Notes:

- Permissions can be changed per role with `PUT /roles/{id}/permissions`
  (Owner only). The Owner role must keep the admin permission.
- There is no role creation API; `role.is_system` exists but custom roles
  cannot be created through the API. `[TODO / UNCLEAR IN CODE]`
- The percentage of the discount limit is computed per role name plus the
  `sales.discount_above_limit` permission, not per tenant or plan.

### 2.2 Licence and trial states (`backend/app/domain/licence.py`)

| Status | When it occurs | `activated` value | Does it block features? | Message shown |
|---|---|---|---|---|
| `trial` | No stored licence and `today <= trial_start + trial_days` (default 30 days) | true | No | "Trial is active for N more days." |
| `trial_expired` | No stored licence and trial ended | false | No | "Trial period is over. Shop data stays available. Activate a licence." |
| `active` | Valid stored licence (`MDS1` signed token), not expired, machine code matches or not set | true | No | "Licence is active." |
| `expired` | Stored licence has `expires_at < today` | false | No | "Licence has expired. Shop data stays available." |
| `invalid_machine` | Stored licence has a `machine_code` that differs from this PC's code | false | No | "Licence belongs to a different computer." |
| `invalid` | Stored `setting` value fails signature or payload checks | false | No | "The saved licence file is not valid. Activate a new licence." |

Licence payload fields (`LicencePayload`): `version` (must be 1),
`licence_id` (1–80), `licensee` (1–160), `issued_at`, `expires_at`,
`machine_code` (optional, max 40), `features` (list of strings).

Licence token format (`app/common/signing.py`):
`MDS1.<base64url(canonical_json)>.<base64url(ed25519_signature)>`. Canonical
JSON sorts keys, uses compact separators `,` and `:`, ASCII only. Update
packages use prefix `MDU1`.

Machine code (`machine_code()`): SHA-256 of Windows `MachineGuid` from
`HKLM\SOFTWARE\Microsoft\Cryptography`, or `platform.node()` plus
`uuid.getnode()` when that is unavailable, formatted as 16 uppercase hex
characters grouped as `XXXX-XXXX-XXXX-XXXX`.

Trial start: first `licence_status()` call without a stored licence writes
`setting` key `licence_trial_started` with the current date. Trial length is
`MEDISTORE_TRIAL_DAYS` (default 30).

`features` are parsed and returned in `LicenceOut` and shown in API
responses, but **no code reads `features` to gate any screen or endpoint**.
`[TODO / UNCLEAR IN CODE]`

### 2.3 Update verification (not a subscription feature)

`backend/app/domain/updates.py` verifies a signed JSON token with prefix
`MDU1` using `MEDISTORE_UPDATE_PUBLIC_KEY_HEX`. Payload fields: `version`
(1–30), `released_at` (1–40 string), `notes` (max 2000), `sha256` (max 64),
`url` (max 500). It compares dotted numeric versions to set `is_newer`. It
does not download or install anything. `[TODO / UNCLEAR IN CODE]` (no update
install flow).

## 3. Lifecycle sequence

The diagram shows the real lifecycle and marks the subscription stages that
do not exist in code.

```mermaid
sequenceDiagram
    actor Owner
    participant UI as Licence.tsx
    participant API as FastAPI
    participant Dom as domain/licence.py
    participant Tool as tools/licence_tool.py
    participant DB as SQLCipher DB

    Note over Owner,DB: Stage A - Trial start (first status call)
    UI->>API: GET /licence (Bearer)
    API->>Dom: licence_status(session, settings)
    Dom->>DB: Read setting "licence" (none)
    Dom->>DB: Insert setting "licence_trial_started" = today
    Dom-->>API: status "trial", trial_ends_at, days left
    API-->>UI: 200 LicenceOut

    Note over Tool: Vendor side (offline)
    Owner->>Tool: keygen / licence --private-key ... --days 365
    Tool-->>Owner: MDS1.<payload>.<signature>

    Note over Owner,DB: Stage B - Activation (no checkout or payment gateway)
    Owner->>UI: Paste licence text, click "Activate licence"
    UI->>API: POST /licence/activate {licence_key}
    API->>API: Require admin.users_licence_restore
    API->>Dom: activate_licence(...)
    Dom->>Dom: decode_signed_json(prefix "MDS1"), check payload
    Dom->>Dom: Check machine_code if present, check expires_at >= today
    Dom->>DB: Upsert setting "licence" = token
    Dom->>DB: Append audit "licence.activated"
    Dom->>Dom: licence_status(...) -> "active"
    API-->>UI: 200 LicenceOut (active, licensee, expires_at, days_left)

    Note over Owner,DB: Stage C - Runtime status checks (non-blocking)
    UI->>API: GET /licence or GET /system/diagnostics
    API->>Dom: licence_status(...)
    alt Today after expires_at
        Dom-->>API: status "expired", activated false
    else machine code mismatch
        Dom-->>API: status "invalid_machine", activated false
    else valid
        Dom-->>API: status "active", activated true
    end
    API-->>UI: Status shown to owner; data access stays open

    Note over Owner,DB: Not implemented in code (no routes or jobs)
    Note over Owner,API: Signup/trial-to-paid checkout - NOT PRESENT
    Note over Owner,API: Payment webhook handling - NOT PRESENT (no /webhook route)
    Note over API,DB: Renewal charge and invoice - NOT PRESENT
    Note over API,DB: Payment failure / grace period / dunning - NOT PRESENT
    Note over Owner,API: Cancellation / downgrade - NOT PRESENT
```

### Entitlement enforcement on a request (real flow)

```mermaid
sequenceDiagram
    actor User
    participant UI as React screen
    participant Nav as App.tsx nav gating
    participant API as FastAPI dependency
    participant Dom as Domain check
    User->>Nav: Sign in
    Nav->>UI: Show button only if permission present
    User->>UI: Perform action
    UI->>API: Request with Bearer token
    API->>API: authenticate() loads role permissions
    API->>API: require_permission(code) -> 403 if missing
    API->>Dom: Extra checks (discount limit, supervisor, approval value)
    Dom-->>API: 422/403 on violation
    API-->>UI: 2xx success or error detail
```

## 4. Enforcement points (exact files)

| Check | File and symbol |
|---|---|
| Route permission dependency | `backend/app/api/deps.py:require_permission`, `get_current_user`; used in every router (`users.py`, `roles.py`, `audit.py`, `settings.py`, `catalogue.py`, `tax_rates.py`, `number_series.py`, `stock.py`, `purchases.py`, `billing.py`, `customers.py`, `cash_shifts.py`, `reports.py`, `backups.py`, `system.py`) |
| Role seeding and permission catalogue | `backend/app/domain/permissions.py:seed_default_roles`, `PERMISSION_CATALOG`, `DEFAULT_ROLES` |
| Discount limit by role/permission | `backend/app/domain/billing.py:discount_limit_basis_points`, `_finalise_invoice` |
| Scheduled drugs permission and supervisor | `backend/app/domain/billing.py:_finalise_invoice`, `_check_supervisor` |
| Stock adjustment approval limit | `backend/app/api/stock.py:_check_adjustment_approval` (limit constant `ADJUSTMENT_APPROVAL_LIMIT_PAISE = 50000` in `domain/stock.py`) |
| Count reconcile approval value | `backend/app/api/stock.py:reconcile_stock_count_endpoint` calls `_check_adjustment_approval` |
| Opening stock needs adjust permission | `backend/app/api/stock.py:create_batch_endpoint` |
| Cost reports and exports | `backend/app/api/reports.py` (`CostUser` dependency, `COST_REPORTS` check in `export_report_endpoint`) |
| Owner keeps admin permission | `backend/app/domain/auth.py:set_role_permissions` |
| At least one active Owner | `backend/app/domain/auth.py:update_user` |
| Licence/trial status | `backend/app/domain/licence.py:licence_status` (never raises, never blocks) |
| Licence activation | `backend/app/domain/licence.py:activate_licence`; route `POST /licence/activate` in `app/api/system.py` with `AdminUser` |
| Update verification | `backend/app/domain/updates.py:verify_update_package`; route `POST /updates/verify` with `AdminUser` |
| Frontend navigation guard | `frontend/src/App.tsx` (header buttons and Home tiles check `user.permissions.includes(...)`) |
| Frontend cost tab guard | `frontend/src/Reports.tsx` (`visibleTabs` filters `costOnly` by `canViewCost`) |
| Frontend settings edit guard | `frontend/src/Settings.tsx` (`isAdmin` disables inputs and save) |
| Frontend licence admin guard | `frontend/src/Licence.tsx` (`isAdmin` hides activation/update forms) |
| Subscription / plan tier gates | **None exist** `[TODO / UNCLEAR IN CODE]` |

## 5. Local testing

### 5.1 Licence status on a fresh database

Start the backend with a temporary data folder (see
[03-manual-qa-testing-playbook.md](./03-manual-qa-testing-playbook.md)) and
call:

```bash
curl -i http://127.0.0.1:8000/licence -H "Authorization: Bearer $TOKEN"
```

Expected: `status: "trial"`, `activated: true`, `trial_ends_at` set,
`trial_days_left` from `MEDISTORE_TRIAL_DAYS`, `machine_code` filled.

### 5.2 Generate keys, licence and update package

Run with the backend environment (tool inserts `backend/` on `sys.path`):

```bash
cd backend
uv run --frozen python ../tools/licence_tool.py keygen
```

Output: `private_key_hex=...` and `public_key_hex=...`. Set the app public keys
to the generated public key before starting the backend, for example in
PowerShell:

```powershell
$env:MEDISTORE_LICENCE_PUBLIC_KEY_HEX = "<public_key_hex>"
$env:MEDISTORE_UPDATE_PUBLIC_KEY_HEX = "<public_key_hex>"
```

The development key is `DEV_PUBLIC_KEY_HEX` in `backend/app/config.py`; signed
tokens made with the matching development private key are not in the
repository.

Create a licence bound to the machine code shown in `GET /licence`:

```bash
uv run --frozen python ../tools/licence_tool.py licence \
  --private-key <private_key_hex> \
  --licence-id LIC-1001 \
  --licensee "Sri Sai Medical Store" \
  --days 365 \
  --machine-code "XXXX-XXXX-XXXX-XXXX" \
  --features "reports,backup"
```

The command prints one line: `MDS1.<payload>.<signature>`.

Create an update package:

```bash
uv run --frozen python ../tools/licence_tool.py update \
  --private-key <private_key_hex> \
  --version 0.2.0 \
  --notes "Faster billing." \
  --sha256 "" \
  --url ""
```

The command prints one line: `MDU1.<payload>.<signature>`.

### 5.3 Activate and verify with curl

```bash
BASE=http://127.0.0.1:8000
AUTH="Authorization: Bearer $TOKEN"

# Activate licence (Owner token)
curl -i -X POST $BASE/licence/activate \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"licence_key":"MDS1.<paste payload>.<paste signature>"}'

# Verify update package (Owner token)
curl -i -X POST $BASE/updates/verify \
  -H "$AUTH" -H "Content-Type: application/json" \
  -d '{"package":"MDU1.<paste payload>.<paste signature>"}'

# Read status again
curl -i $BASE/licence -H "$AUTH"
```

Expected results:

- Valid licence for this machine: 200 with `status: "active"`. Audit entry
  `licence.activated`. DB `setting` row key `licence` holds the token.
- Licence signed with another key or edited text: 422 "Licence file is not
  valid or its signature does not match.".
- Licence with another `machine_code`: 422 "Licence belongs to a different
  computer.".
- Licence past `expires_at`: 422 "Licence has expired.".
- Valid update package: 200 with version, release date, notes, sha256, url,
  current version, `is_newer`; audit `update.verified`.
- Setting a stored licence to an invalid value in the DB makes `GET /licence`
  return `status: "invalid"`; access is still not blocked.
- Non-admin token on `/licence/activate` or `/updates/verify` returns 403.
- `/webhook` or any payment route does not exist; expect 404.

### 5.4 Test role entitlements locally

Use the staff accounts from
[03-manual-qa-testing-playbook.md](./03-manual-qa-testing-playbook.md) (for
example `neha` Cashier, `vikram` Inventory) and call protected endpoints with
their tokens. Expected 403 results are listed in section 4.2 of the QA
playbook. Because there are no subscription gates, no plan simulation, CLI
webhook replay or checkout step is available.
