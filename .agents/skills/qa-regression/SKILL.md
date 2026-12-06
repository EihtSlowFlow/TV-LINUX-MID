---
name: qa-regression
description: Use this skill when writing pytest tests, diagnosing bugs, checking frontend builds, planning quality checks, or verifying LAN remote control flows.
---
# Name: Quality Assurance and Regression

## Description
Use this skill to define and run a proportionate verification plan across backend endpoints, OS command mocks, frontend builds, and manual LAN checks.

## Universal Rules (Mandatory)
- Always mock `subprocess.run` and `subprocess.Popen` in backend unit/API tests so running `pytest` never kills the developer's browser, changes host volume, or powers off the machine.
- Reproduce or document a reported failure before changing behavior when feasible.
- Test the happy path, invalid input (unknown `app_id`, invalid volume delta), and OS failure modes (missing binary, non-zero exit code).
- Report checks actually executed separately from checks proposed or blocked by the environment (e.g., testing on a physical phone over Wi-Fi).
- Prefer existing project commands (`pytest`, `npm run build`); do not install extra linters or test frameworks solely to satisfy a skill.

## Guidelines & Patterns
- Use FastAPI `TestClient` to verify HTTP status codes, JSON shapes, and router wiring.
- Run `npm run build` in `frontend/` to catch JSX, import, Tailwind, or PWA manifest regressions before finishing frontend tasks.
- Perform a manual LAN smoke test on the target notebook for real `playerctl`, `pactl`, and browser `--app` window behavior after modifying `linux_ctrl.py`.
- Keep test files under `backend/tests/` mirroring router/service names (`test_apps.py`, `test_media.py`, `test_linux_ctrl.py`).

## Code Example (Minimal and Atomic)
```python
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_unknown_app_returns_404() -> None:
    with patch("app.services.linux_ctrl.open_platform") as mock_open:
        response = client.post("/api/apps/nonexistent")
        assert response.status_code == 404
        mock_open.assert_not_called()
```
