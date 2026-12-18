# Medistore desktop shell

pywebview window for the Medistore app. The shell:

1. finds one free port on `127.0.0.1`,
2. starts the FastAPI backend from `backend/.venv` on that port,
3. waits until the backend answers,
4. opens the UI in a pywebview window (WebView2 on Windows),
5. stops the backend when the window closes.

The UI is a placeholder stage. Until the backend serves the built frontend, the
window opens the Vite dev server at `http://127.0.0.1:5173`. Set
`MEDISTORE_UI_URL` to open a different address.

## Commands

Run from the project root.

```bash
# one time: backend and desktop environments
cd backend && uv sync && cd ..
cd desktop && uv sync && cd ..

# terminal 1: frontend dev server
cd frontend && npm run dev

# terminal 2: desktop shell
cd desktop && uv run python main.py
```

Close the window, or press `Ctrl+C` in the terminal, to stop the backend.
