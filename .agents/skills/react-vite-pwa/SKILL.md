---
name: react-vite-pwa
description: Use this skill when implementing React components, hooks, Vite configuration, PWA manifest/service worker, or centralized fetch/WebSocket API clients in frontend/.
---
# Name: React + Vite PWA

## Description
Use this skill for client-side application logic and build configuration under `frontend/`. Keep styling details aligned with `tailwind-mobile-ui`.

## Universal Rules (Mandatory)
- Inspect `frontend/package.json` and `frontend/vite.config.js` before adding packages or changing build settings.
- Use functional React components and standard hooks (`useState`, `useEffect`, `useCallback`); do not introduce Redux, Zustand, or heavy router libraries for a single-screen remote.
- Centralize all backend HTTP calls in `frontend/src/api/client.js` using relative `/api/...` paths so both Vite dev proxy and production single-origin serving work seamlessly.
- Handle loading states, HTTP errors, and unreachable-host failures gracefully so the remote indicates when the notebook is offline.
- Drive the platform button grid dynamically from `GET /api/apps`; never hardcode streaming platform URLs in React.

## Guidelines & Patterns
- Configure `server.proxy['/api'] = 'http://localhost:8000'` in `vite.config.js` for local development.
- Configure `vite-plugin-pwa` with `display: 'standalone'`, `orientation: 'portrait'`, and proper 192x192 / 512x512 icons so Android installs it like a native remote app.
- Poll `/api/health` conservatively (or on visibility change / action failure) to update the connection indicator without draining phone battery.
- Keep components focused: `AppGrid.jsx`, `MediaControls.jsx`, `PowerBar.jsx`.

## Code Example (Minimal and Atomic)
```javascript
export async function postAction(endpoint, body = null) {
    const response = await fetch(`/api${endpoint}`, {
        method: 'POST',
        headers: body ? { 'Content-Type': 'application/json' } : undefined,
        body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) throw new Error(`Request failed (${response.status})`);
    return response.json();
}
```
