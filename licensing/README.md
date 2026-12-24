# MediStore Central Licensing

The licensing server is separate from the desktop backend and PostgreSQL database. It owns customer, licence, activation-key and device records. It never receives shop, patient, stock or sales data.

## Layout

- `server/`: FastAPI, SQLAlchemy, Alembic and PostgreSQL licensing API
- `dashboard/`: React/TypeScript/Vite administration UI
- `dashboard/dist/`: build output served by the licensing server at `/dashboard`

## Local development

PostgreSQL is required only for the licensing server.

```powershell
cd licensing/server
uv sync --group dev
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

In another terminal:

```powershell
cd licensing/dashboard
npm install
npm run dev
```

The dashboard uses `http://127.0.0.1:5174` by default. The server must allow that origin through `LICENSING_ALLOWED_ORIGINS`.

## Configuration

Environment variables use the `LICENSING_` prefix:

| Variable | Purpose |
|---|---|
| `LICENSING_DATABASE_URL` | PostgreSQL SQLAlchemy URL |
| `LICENSING_SIGNING_KEY_FILE` | Protected Ed25519 signing private key file |
| `LICENSING_SIGNING_KEY_HEX` | Development-only signing key value |
| `LICENSING_SIGNING_KID` | Certificate key identifier |
| `LICENSING_ALLOWED_ORIGINS` | Comma-separated dashboard origins |
| `LICENSING_ADMIN_SESSION_HOURS` | Admin bearer-session lifetime |
| `LICENSING_MAX_FAILED_LOGIN_ATTEMPTS` | Failed admin logins before lockout |
| `LICENSING_ACCOUNT_LOCK_MINUTES` | Admin account lock duration |

Never store the signing private key in git or the desktop executable.

## Signing keys

Generate and manage signing keys only on the licensing host:

```powershell
cd licensing/server
uv run python -m app.cli generate-signing-key --output C:\Secure\medistore-signing.key
uv run python -m app.cli show-public-key
uv run python -m app.cli create-admin --username admin
```

Build the desktop with the matching production public key through `MEDISTORE_LICENSING_PUBLIC_KEY_HEX`. Allow `MEDISTORE_LICENSING_DEVELOPMENT=true` and HTTP localhost only in a development build.

## PostgreSQL and migrations

Use a dedicated database and least-privilege account. Run migrations only in a maintenance or deployment job:

```powershell
cd licensing/server
uv run alembic upgrade head
```

The migration is forward-only. Back up PostgreSQL before upgrades.

## HTTPS deployment

Production must terminate HTTPS at a reverse proxy or platform edge. Forward API and dashboard traffic to the licensing FastAPI process. Configure HSTS and a strict CORS origin list. Protect PostgreSQL and the signing key file with host or secret-manager permissions.

The desktop client refuses plain HTTP except for `http://localhost` or `http://127.0.0.1` when an explicit development flag is enabled.

## API summary

- `POST /api/v1/devices/activate`: key plus Ed25519-signed activation
- `POST /api/v1/devices/revalidate`: registered-device signed revalidation
- `GET /api/v1/health`: licensing service health
- `/api/v1/admin/*`: admin authentication, customers, licences, devices, pending replacements, events and audit

## Desktop certificate behavior

Desktop certificates use `MDL2` licence tokens and `MDD1` device tokens. The device private key is DPAPI-wrapped in the local data folder and is never sent to PostgreSQL or the licensing server.

Expired terms enter offline grace, while suspended, revoked or deactivated status is immediate. After grace or expiry, business writes become read-only. Reads, sign-in, backups, restore and exports remain available.

## Validation

```powershell
cd licensing/server
uv run ruff check .
uv run mypy app
uv run pytest

cd ../dashboard
npm run build
```

Tests use PostgreSQL through `pgserver` for local execution. Clean Windows, real HTTPS and second-PC replacement behavior require manual validation.
