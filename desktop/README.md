# Medistore desktop shell

pywebview window for the Medistore app. The shell:

1. finds one free port on `127.0.0.1`,
2. starts the FastAPI backend from `backend/.venv` on that port,
3. waits until the backend answers,
4. opens the UI in a pywebview window (WebView2 on Windows),
5. stops the backend when the window closes.

When `frontend/dist` exists, the backend serves the built UI and the window
opens it on the backend's localhost port. Otherwise, the shell uses the Vite
development server at `http://127.0.0.1:5173` and starts the backend on port
8000 for the Vite API proxy. Set `MEDISTORE_UI_URL` to override the UI address.

## Commands

Run from the project root.

```bash
# one time: backend, desktop and frontend environments
cd backend && uv sync && cd ..
cd desktop && uv sync && cd ..
cd frontend && npm ci && cd ..

# production UI: build once; desktop shell serves frontend/dist
cd frontend && npm run build && cd ..

# launch the desktop application
cd desktop && uv run python main.py
```

For frontend development, start `npm run dev` in a separate terminal and set
`MEDISTORE_UI_URL=http://127.0.0.1:5173` before launching the desktop shell.

Close the window, or press `Ctrl+C` in the terminal, to stop the backend.
