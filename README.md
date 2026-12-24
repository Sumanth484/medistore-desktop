# Medical Store Management System

Local-first desktop application for a single Windows shop computer.

The app uses a Python FastAPI backend, a React screen inside a pywebview window,
and an encrypted SQLite database. It installs as one `.exe`.

This repository is the single home for the desktop app, the backend and the
installer. See `docs/` for the engineering blueprint.

## Folder structure

| Folder | Purpose |
|---|---|
| `backend/` | Python FastAPI service, SQLAlchemy models, Alembic migrations and tests |
| `desktop/` | pywebview shell, native bridge and single-instance lock |
| `frontend/` | React + TypeScript + Tailwind UI, built with Vite |
| `packaging/` | PyInstaller and Inno Setup scripts for the signed `.exe` |
| `docs/` | Blueprint, decision records and operator guides |
| `tools/` | Seed data, test dataset generators and diagnostic scripts |
| `licensing/server/` | Separate PostgreSQL/FastAPI central licensing service |
| `licensing/dashboard/` | Separate React/TypeScript licensing administration dashboard |

## Status

The backend API and React frontend feature modules are implemented. Run the
components locally as described below during development.

## Prerequisites

Install these tools before starting the application:

- Windows 10 22H2 or Windows 11
- Python 3.12
- `uv` for Python dependencies
- Node.js 22.12 or later
- npm
- Microsoft Edge/WebView2 for the desktop shell

Verify the tools from PowerShell:

```powershell
python --version
uv --version
node --version
npm --version
```

## Initial setup

Run these commands once from the repository root:

```powershell
cd backend
uv sync
cd ..

cd desktop
uv sync
cd ..

cd frontend
npm ci
cd ..
```

## Start the frontend

Open a terminal in the repository root:

```powershell
cd frontend
npm run dev
```

The frontend is available at `http://127.0.0.1:5173`. The Vite development
server proxies `/api` requests to `http://127.0.0.1:8000`.

Useful frontend commands:

```powershell
npm run typecheck
npm run build
npm run preview
```

`npm run preview` serves the production build at `http://127.0.0.1:4173`.

## Start the backend

Open another terminal in the repository root:

```powershell
cd backend
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The backend API is available at `http://127.0.0.1:8000`, with Swagger UI at
`http://127.0.0.1:8000/docs` and health checking at
`http://127.0.0.1:8000/health`.

Keep the backend terminal running while using the frontend.

Useful backend commands:

```powershell
cd backend
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests
uv run alembic upgrade head
```

## Start the complete desktop version

Build the React UI first so the desktop shell can load it directly from the
local backend:

```powershell
cd frontend
npm ci
npm run build
cd ..
```

Then start the desktop shell:

```powershell
cd desktop
uv sync
uv run python main.py
```

The shell starts FastAPI on a free localhost port and opens the built UI from
that same origin, so API requests use the selected backend port automatically.
Close the desktop window to stop the backend process.

To use the Vite development UI instead, start the backend on port `8000` and
the frontend dev server in separate terminals:

```powershell
cd backend
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm run dev
```

For the desktop shell to open the Vite server, start `desktop/main.py` with
`MEDISTORE_UI_URL` set:

```powershell
cd desktop
$env:MEDISTORE_UI_URL = "http://127.0.0.1:5173"
uv run python main.py
```

## Build a downloadable Windows installer

Build the installer on a Windows machine with Python 3.12, `uv`, Node.js 22.12
or later, npm and Inno Setup 6 installed. Microsoft Edge WebView2 Runtime must
be present on computers where the installer will run.

From the repository root, open PowerShell and run:

```powershell
.\packaging\build.ps1
```

The script builds the React UI, packages the backend and desktop shell into
private application folders, then compiles the installer. The downloadable
installer is written to
`packaging/output/MedistoreSetup-0.1.0.exe`. Share that installer, not the
intermediate folders under `packaging/build/`.

If Inno Setup is installed in a non-standard location, set its compiler path
before running the script:

```powershell
$env:INNO_SETUP_COMPILER = "C:\Tools\Inno Setup 6\ISCC.exe"
.\packaging\build.ps1
```

To build the application folders without compiling the installer:

```powershell
.\packaging\build.ps1 -SkipInstaller
```

Before distributing a release, install it on a clean Windows PC and verify
first-run owner setup, billing, database persistence after restart, and
uninstallation. The installer is currently unsigned, so Windows SmartScreen
may show a warning. A production release should be code-signed.

## Run frontend and backend together

Use two terminals:

```text
Terminal 1: cd frontend && npm run dev
Terminal 2: cd backend  && uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:5173` in the browser or through the desktop shell.

## Central machine-bound licensing

The desktop remains offline-first. It stores shop data only in local SQLCipher SQLite. A separate PostgreSQL licensing server manages customers, subscriptions, activation keys and registered devices.

- Desktop activation is signed with a DPAPI-wrapped Ed25519 device key.
- The licensing server never receives shop, patient or stock records.
- The 30-day trial is local and begins when the activation screen or bootstrap status is first opened.
- Expired terms enter offline grace; suspended, revoked or deactivated devices become read-only immediately.
- Reads, sign-in, backups, restore, exports and reports remain available in read-only mode.
- The `licensing/dashboard/` build is separate and served by the licensing server at `/dashboard`.

See `licensing/README.md` for PostgreSQL setup, signing keys, HTTPS deployment and backup guidance.

## Ground rules

- Only the backend touches the database.
- Money is stored in whole paise. Quantity is stored in whole base units.
- Never commit databases, backups, keys or real shop data. See `.gitignore`.
