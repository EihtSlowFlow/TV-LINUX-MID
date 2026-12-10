import subprocess
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import auth


def test_pin_disabled_by_default_and_for_whitespace(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert client.get("/api/auth/status").json() == {"status": "ok", "pin_required": False}
    assert client.post("/api/auth/verify", json={"pin": "anything"}).status_code == 200

    monkeypatch.setenv("TV_REMOTE_PIN", "   ")
    assert client.get("/api/auth/status").json() == {"status": "ok", "pin_required": False}
    assert client.get("/api/apps").status_code == 200

    # Stale client auth frames over WS remain harmless when PIN is disabled
    with client.websocket_connect("/ws/touchpad") as ws:
        ws.send_json({"type": "auth", "pin": "old-pin"})
        assert ws.receive_json() == {"status": "ok", "type": "auth"}


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/apps", None),
        ("POST", "/api/apps/netflix", None),
        ("POST", "/api/apps/youtube/search", {"query": "test"}),
        ("POST", "/api/media/play-pause", None),
        ("POST", "/api/media/volume", {"delta": "+5%"}),
        ("GET", "/api/media/audio-outputs", None),
        ("POST", "/api/media/audio-output", {"id": "sink:test"}),
        ("GET", "/api/system/performance", None),
        ("POST", "/api/system/performance", {"mode": "eco"}),
        ("GET", "/api/system/power-saving", None),
        ("POST", "/api/system/power-saving", {"enabled": False}),
        ("POST", "/api/system/browser", None),
        ("POST", "/api/system/standby", None),
        ("POST", "/api/system/wake", None),
        ("POST", "/api/system/suspend", None),
        ("POST", "/api/system/poweroff", None),
        ("GET", "/api/input/status", None),
        ("POST", "/api/input/click", {"button": "left"}),
        ("POST", "/api/input/scroll", {"dy": 1}),
        ("POST", "/api/input/key", {"key": "enter"}),
        ("POST", "/api/input/type", {"text": "hello"}),
    ],
)
def test_protected_routes_require_pin_without_burning_rate_limit(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    path: str,
    body: dict[str, object] | None,
) -> None:
    monkeypatch.setenv("TV_REMOTE_PIN", "2580")

    # Health and auth status stay public without leaking the configured PIN
    assert client.get("/api/health").status_code == 200
    status_resp = client.get("/api/auth/status")
    assert status_resp.json() == {"status": "ok", "pin_required": True}
    assert "2580" not in status_resp.text

    # Repeat more than MAX_FAILED_ATTEMPTS with no header: must remain 401, not 429
    for _ in range(auth.MAX_FAILED_ATTEMPTS + 2):
        resp = client.request(method, path, json=body)
        assert resp.status_code == 401
        assert resp.json() == {"detail": "PIN required"}


def test_http_pin_accepts_valid_and_rejects_wrong(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TV_REMOTE_PIN", "2580")

    wrong = client.get("/api/apps", headers={"X-TV-Pin": "0000"})
    assert wrong.status_code == 401
    assert wrong.json() == {"detail": "Invalid PIN"}
    assert "2580" not in wrong.text

    too_long = client.get("/api/apps", headers={"X-TV-Pin": "1" * 100})
    assert too_long.status_code == 401

    ok = client.get("/api/apps", headers={"X-TV-Pin": "2580"})
    assert ok.status_code == 200
    assert ok.json()["status"] == "ok"

    assert client.post("/api/auth/verify", json={"pin": "2580"}).status_code == 200
    assert client.post("/api/auth/verify", json={"pin": "9999"}).status_code == 401
    assert client.post("/api/auth/verify", json={"pin": ""}).status_code == 422
    assert client.post("/api/auth/verify", json={"pin": "2580", "extra": 1}).status_code == 422


def test_pin_rate_limit_blocks_after_max_failures_and_recovers(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TV_REMOTE_PIN", "2580")
    fake_now = 1000.0

    with patch("app.auth.time.monotonic", side_effect=lambda: fake_now):
        for _ in range(auth.MAX_FAILED_ATTEMPTS):
            resp = client.post("/api/auth/verify", json={"pin": "1111"})
            assert resp.status_code == 401

        # Even the right PIN is blocked inside the 60s window
        blocked = client.post("/api/auth/verify", json={"pin": "2580"})
        assert blocked.status_code == 429
        assert blocked.json() == {"detail": "Too many PIN attempts"}

        blocked_api = client.get("/api/apps", headers={"X-TV-Pin": "2580"})
        assert blocked_api.status_code == 429

        # Another IP on the LAN is unaffected
        assert auth.verify_pin_candidate("2580", "192.168.1.99") is True

        # After the window expires, valid PIN succeeds again
        fake_now += auth.RATE_LIMIT_WINDOW_SECONDS + 1.0
        recovered = client.post("/api/auth/verify", json={"pin": "2580"})
        assert recovered.status_code == 200


def test_successful_pin_resets_previous_failures(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TV_REMOTE_PIN", "secret-42")
    for _ in range(auth.MAX_FAILED_ATTEMPTS - 1):
        assert client.post("/api/auth/verify", json={"pin": "nope"}).status_code == 401

    assert client.post("/api/auth/verify", json={"pin": "secret-42"}).status_code == 200

    # Budget is fresh again
    assert client.post("/api/auth/verify", json={"pin": "nope"}).status_code == 401


def test_ws_touchpad_requires_auth_frame_when_pin_enabled(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TV_REMOTE_PIN", "7391")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")

    # Non-auth first frame is rejected without executing subprocess
    with client.websocket_connect("/ws/touchpad") as ws:
        ws.send_json({"type": "move", "dx": 10, "dy": 10})
        assert ws.receive_json() == {"status": "error", "detail": "PIN required"}
        with pytest.raises(WebSocketDisconnect) as exc_info:
            ws.receive_text()
        assert exc_info.value.code == 4401

    # Wrong PIN frame closes with 4401
    with client.websocket_connect("/ws/touchpad") as ws:
        ws.send_json({"type": "auth", "pin": "0000"})
        assert ws.receive_json() == {"status": "error", "detail": "Invalid PIN"}
        with pytest.raises(WebSocketDisconnect) as exc_info:
            ws.receive_text()
        assert exc_info.value.code == 4401

    # Valid PIN frame unlocks the session
    ok = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
    with patch("app.services.linux_ctrl.subprocess.run", return_value=ok) as mock_run:
        with client.websocket_connect("/ws/touchpad") as ws:
            ws.send_json({"type": "auth", "pin": "7391"})
            assert ws.receive_json() == {"status": "ok", "type": "auth"}
            ws.send_json({"type": "click", "button": "left"})
            assert ws.receive_json() == {"status": "ok", "type": "click"}

    mock_run.assert_called_once()


def test_ws_touchpad_rate_limit_and_timeout(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TV_REMOTE_PIN", "7391")

    with patch("app.routers.input.WS_AUTH_TIMEOUT_SECONDS", 0.05):
        with client.websocket_connect("/ws/touchpad") as ws:
            assert ws.receive_json() == {"status": "error", "detail": "PIN required"}
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_text()
            assert exc_info.value.code == 4401

    for _ in range(auth.MAX_FAILED_ATTEMPTS):
        assert client.post("/api/auth/verify", json={"pin": "bad"}).status_code == 401

    with client.websocket_connect("/ws/touchpad") as ws:
        ws.send_json({"type": "auth", "pin": "7391"})
        assert ws.receive_json() == {"status": "error", "detail": "Too many PIN attempts"}
        with pytest.raises(WebSocketDisconnect) as exc_info:
            ws.receive_text()
        assert exc_info.value.code == 4429

