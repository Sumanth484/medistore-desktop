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

## Status

Repository skeleton only. No packages are installed and no feature code is written yet.

## Ground rules

- Only the backend touches the database.
- Money is stored in whole paise. Quantity is stored in whole base units.
- Never commit databases, backups, keys or real shop data. See `.gitignore`.
