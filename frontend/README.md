# Medistore frontend

React, TypeScript, Tailwind CSS v4 and Vite. The UI is shown in a pywebview
window and talks to the backend at `http://127.0.0.1:<port>`.

## Stack

- Node.js 22.12 or later
- React 19.3.1, React DOM 19.3.1
- TypeScript 7.1.2
- Vite 8.4.4 with `@vitejs/plugin-react` 6.3.1
- Tailwind CSS 4.3.5 with the `@tailwindcss/vite` plugin

All package versions are pinned in `package.json`. The lock file `package-lock.json`
pins the full dependency tree.

## Commands

Run from the `frontend/` folder.

```bash
npm ci            # install pinned packages from package-lock.json
npm run dev       # dev server on http://127.0.0.1:5173
npm run typecheck # TypeScript check only
npm run build     # typecheck, then build to dist/
npm run preview   # serve the built dist/ on http://127.0.0.1:4173
```

## Layout

| Path | Purpose |
|---|---|
| `index.html` | HTML entry with the `#root` mount point |
| `src/main.tsx` | React entry |
| `src/App.tsx` | Root component placeholder |
| `src/index.css` | Tailwind import |
| `vite.config.ts` | Vite config: React, Tailwind plugin, 127.0.0.1 only |
| `tsconfig.json` | TypeScript config in strict mode |
