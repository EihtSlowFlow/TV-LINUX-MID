---
name: fastapi-backend
description: Use this skill when creating or modifying Python 3.11+ FastAPI routes, Pydantic models, apps.json loading, CORS/static file serving, or backend application wiring.
---
# Name: FastAPI Backend

## Description
Use this skill for backend HTTP/WebSocket application work under `backend/app/`. Delegate all OS command execution to `linux-system-control`.

## Universal Rules (Mandatory)
- Inspect `backend/requirements.txt`, `backend/config/apps.json`, and existing routers before adding endpoints or dependencies.
- Keep routers thin: routers handle HTTP status codes, Pydantic validation, and response serialization; OS execution belongs in `backend/app/services/linux_ctrl.py`.
- Use Pydantic models for request/response bodies and validate inputs explicitly.
- Serve the compiled React frontend (`frontend/dist`) via FastAPI `StaticFiles` in production so API and UI share a single origin (port `8000`).
- Do not introduce databases, ORMs, or background job queues unless explicitly requested; `apps.json` is the configuration source of truth.

## Guidelines & Patterns
- Group endpoints by domain under `backend/app/routers/`: `apps.py`, `media.py`, `system.py`.
- Prefix all API routes with `/api` (e.g., `/api/health`, `/api/apps`, `/api/media/volume`, `/api/system/suspend`).
- Mount static files **after** registering API routers so `/api/*` routes are never shadowed.
- Return consistent JSON payloads (`{"status": "ok", ...}`) and clear HTTP error codes (`400`, `404`, `500`).
- Load `lan-security` when modifying input validation or exposing new endpoints.

## Code Example (Minimal and Atomic)
```python
from fastapi import APIRouter, HTTPException
from app.services import linux_ctrl

router = APIRouter(prefix="/api/apps", tags=["apps"])

@router.post("/{app_id}")
def launch_app(app_id: str) -> dict[str, str]:
    app_entry = linux_ctrl.get_app_by_id(app_id)
    if app_entry is None:
        raise HTTPException(status_code=404, detail="App not found")
    linux_ctrl.open_platform(app_entry["url"])
    return {"status": "launched", "app_id": app_id}
```
