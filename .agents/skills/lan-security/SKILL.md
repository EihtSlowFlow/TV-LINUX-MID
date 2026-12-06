---
name: lan-security
description: Use this skill when reviewing or implementing input validation, command injection defenses, allowlists, LAN exposure boundaries, or optional PIN authentication.
---
# Name: LAN and Command Execution Security

## Description
Use this skill for security-sensitive changes across the FastAPI backend, OS command wrappers, and deployment configuration.

## Universal Rules (Mandatory)
- Never pass user-supplied strings directly to a shell or build command strings with concatenation/f-strings executed via `shell=True`.
- Enforce strict server-side allowlists: `/api/apps/{app_id}` must only launch URLs defined in `backend/config/apps.json`, never arbitrary URLs from the request body.
- Restrict volume deltas to validated bounded values (e.g., `"+5%"`, `"-5%"`, or an integer clamped to `[-20, 20]`).
- Never run the backend service as `root`; run strictly as an unprivileged user via `systemd --user`.
- Do not leak internal tracebacks, filesystem paths, or raw stderr to the client in production responses; log diagnostics server-side.

## Guidelines & Patterns
- Bind to `0.0.0.0:8000` only on trusted private LANs; document firewall rules (`ufw allow from 192.168.0.0/16 to any port 8000 proto tcp`) when relevant.
- Require explicit UI confirmation for destructive actions (`suspend`, `poweroff`), and keep those endpoints `POST`-only (never `GET`).
- If adding optional local authentication (e.g., shared PIN header), read the secret from an environment variable—never hardcode credentials in source code or `apps.json`.
- Validate `apps.json` URLs start with `https://` or `http://` before launching the browser.

## Code Example (Minimal and Atomic)
```python
from typing import Literal
from pydantic import BaseModel

class VolumeRequest(BaseModel):
    delta: Literal["+5%", "-5%", "+10%", "-10%"]
```
