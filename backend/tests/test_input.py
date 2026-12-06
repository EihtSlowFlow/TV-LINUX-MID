import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import create_app
from app.services import linux_ctrl


def _set_x11(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")


def _set_wayland(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")


def _set_headless(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("XDG_SESSION_TYPE", raising=False)


def test_input_status_reports_backend_by_session(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    with patch("app.services.linux_ctrl.shutil.which", return_value="/usr/bin/xdotool"):
        resp = client.get("/api/input/status")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ok",
        "session": "x11",
        "backend": "xdotool",
        "available": True,
    }
    assert "/usr/bin" not in resp.text

    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    with patch("app.services.linux_ctrl.shutil.which", return_value=None):
        resp_wl = client.get("/api/input/status")
    assert resp_wl.json() == {
        "status": "ok",
        "session": "wayland",
        "backend": "ydotool",
        "available": False,
    }

    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("XDG_SESSION_TYPE", raising=False)
    assert client.get("/api/input/status").json() == {
        "status": "ok",
        "session": "unknown",
        "backend": None,
        "available": False,
    }


@pytest.mark.parametrize(
    ("button", "expected_cmd"),
    [
        ("left", ["xdotool", "click", "1"]),
        ("right", ["xdotool", "click", "3"]),
        ("middle", ["xdotool", "click", "2"]),
        ("double", ["xdotool", "click", "--repeat", "2", "--delay", "80", "1"]),
    ],
)
def test_http_click_on_x11(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    button: str,
    expected_cmd: list[str],
) -> None:
    _set_x11(monkeypatch)
    completed = subprocess.CompletedProcess(args=expected_cmd, returncode=0, stdout="", stderr="")
    with patch("app.services.linux_ctrl.subprocess.run", return_value=completed) as mock_run:
        resp = client.post("/api/input/click", json={"button": button})

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "action": "click"}
    assert mock_run.call_args.args[0] == expected_cmd
    assert mock_run.call_args.kwargs["shell"] is False


@pytest.mark.parametrize(
    ("button", "expected_cmd"),
    [
        ("left", ["ydotool", "click", "0xC0"]),
        ("right", ["ydotool", "click", "0xC1"]),
        ("middle", ["ydotool", "click", "0xC2"]),
        ("double", ["ydotool", "click", "--repeat", "2", "--next-delay", "80", "0xC0"]),
    ],
)
def test_http_click_on_wayland(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    button: str,
    expected_cmd: list[str],
) -> None:
    _set_wayland(monkeypatch)
    completed = subprocess.CompletedProcess(args=expected_cmd, returncode=0, stdout="", stderr="")
    with patch("app.services.linux_ctrl.subprocess.run", return_value=completed) as mock_run:
        resp = client.post("/api/input/click", json={"button": button})

    assert resp.status_code == 200
    assert mock_run.call_args.args[0] == expected_cmd
    assert mock_run.call_args.kwargs["shell"] is False


def test_http_scroll_x11_wayland_and_zero_noop(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # dy=0 must not invoke subprocess at all
    assert client.post("/api/input/scroll", json={"dy": 0}).status_code == 200

    _set_x11(monkeypatch)
    ok = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
    with patch("app.services.linux_ctrl.subprocess.run", return_value=ok) as mock_run:
        assert client.post("/api/input/scroll", json={"dy": 3}).status_code == 200
        assert mock_run.call_args.args[0] == ["xdotool", "click", "--repeat", "3", "5"]
        assert client.post("/api/input/scroll", json={"dy": -2}).status_code == 200
        assert mock_run.call_args.args[0] == ["xdotool", "click", "--repeat", "2", "4"]

    _set_wayland(monkeypatch)
    with patch("app.services.linux_ctrl.subprocess.run", return_value=ok) as mock_run:
        assert client.post("/api/input/scroll", json={"dy": 3}).status_code == 200
        assert mock_run.call_args.args[0] == ["ydotool", "mousemove", "--wheel", "--", "0", "-3"]
        assert client.post("/api/input/scroll", json={"dy": -2}).status_code == 200
        assert mock_run.call_args.args[0] == ["ydotool", "mousemove", "--wheel", "--", "0", "2"]


@pytest.mark.parametrize(
    ("key", "x_key", "y_seq"),
    [
        ("enter", "Return", ["28:1", "28:0"]),
        ("escape", "Escape", ["1:1", "1:0"]),
        ("up", "Up", ["103:1", "103:0"]),
        ("fullscreen", "f", ["33:1", "33:0"]),
        ("back", "Alt_L+Left", ["56:1", "105:1", "105:0", "56:0"]),
        ("seek_back", "j", ["36:1", "36:0"]),
        ("seek_forward", "l", ["38:1", "38:0"]),
    ],
)
def test_http_key_press_maps_allowlist(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    x_key: str,
    y_seq: list[str],
) -> None:
    ok = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")

    _set_x11(monkeypatch)
    with patch("app.services.linux_ctrl.subprocess.run", return_value=ok) as mock_run:
        resp = client.post("/api/input/key", json={"key": key})
    assert resp.status_code == 200
    assert mock_run.call_args.args[0] == ["xdotool", "key", "--clearmodifiers", x_key]

    _set_wayland(monkeypatch)
    with patch("app.services.linux_ctrl.subprocess.run", return_value=ok) as mock_run:
        resp_wl = client.post("/api/input/key", json={"key": key})
    assert resp_wl.status_code == 200
    assert mock_run.call_args.args[0] == ["ydotool", "key", *y_seq]


def test_http_type_text_uses_separator_and_optional_submit(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ok = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
    _set_x11(monkeypatch)
    with patch("app.services.linux_ctrl.subprocess.run", return_value=ok) as mock_run:
        resp = client.post("/api/input/type", json={"text": "--leading-dash", "submit": True})
    assert resp.status_code == 200
    assert [call.args[0] for call in mock_run.call_args_list] == [
        ["xdotool", "type", "--clearmodifiers", "--delay", "12", "--", "--leading-dash"],
        ["xdotool", "key", "--clearmodifiers", "Return"],
    ]

    _set_wayland(monkeypatch)
    with patch("app.services.linux_ctrl.subprocess.run", return_value=ok) as mock_run:
        resp_wl = client.post("/api/input/type", json={"text": "breaking bad", "submit": False})
    assert resp_wl.status_code == 200
    assert [call.args[0] for call in mock_run.call_args_list] == [
        ["ydotool", "type", "--key-delay", "12", "--", "breaking bad"],
    ]


@pytest.mark.parametrize(
    ("route", "payload"),
    [
        ("/api/input/click", {"button": "evil"}),
        ("/api/input/click", {"button": "left", "extra": 1}),
        ("/api/input/scroll", {"dy": 11}),
        ("/api/input/scroll", {"dy": -11}),
        ("/api/input/key", {"key": "Alt+F4"}),
        ("/api/input/key", {"key": "Return"}),
        ("/api/input/key", {"key": "up;whoami"}),
        ("/api/input/type", {"text": ""}),
        ("/api/input/type", {"text": "x" * 201}),
        ("/api/input/type", {"text": "line1\nline2"}),
        ("/api/input/type", {"text": "null\x00byte"}),
        ("/api/input/type", {"text": "esc\x1b[A"}),
    ],
)
def test_http_input_rejects_invalid_payloads(
    client: TestClient,
    route: str,
    payload: dict[str, object],
) -> None:
    assert client.post(route, json=payload).status_code == 422


def test_http_input_errors_hide_internal_details(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=FileNotFoundError("ydotool")):
        missing = client.post("/api/input/click", json={"button": "left"})
    assert missing.status_code == 500
    assert missing.json() == {"detail": "System command unavailable"}
    assert "ydotool" not in missing.text

    err = subprocess.CalledProcessError(
        returncode=1,
        cmd=["ydotool"],
        stderr="ydotool: failed to connect to /tmp/.ydotool_socket",
    )
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=err):
        failed = client.post("/api/input/key", json={"key": "enter"})
    assert failed.status_code == 500
    assert failed.json() == {"detail": "System command failed"}
    assert ".ydotool_socket" not in failed.text

    _set_headless(monkeypatch)
    assert client.post("/api/input/key", json={"key": "enter"}).status_code == 500


def test_ws_touchpad_moves_clicks_scrolls_and_validates(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_x11(monkeypatch)
    commands: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        commands.append(args)
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        with client.websocket_connect("/ws/touchpad") as ws:
            ws.send_json({"type": "move", "dx": 0, "dy": 0})
            ws.send_json({"type": "move", "dx": -18, "dy": 24})
            ws.send_json({"type": "scroll", "dy": 2})

            ws.send_json({"type": "click", "button": "left"})
            assert ws.receive_json() == {"status": "ok", "type": "click"}

            ws.send_json({"type": "key", "key": "fullscreen"})
            assert ws.receive_json() == {"status": "ok", "type": "key"}

            ws.send_json({"type": "type", "text": "naruto", "submit": True})
            assert ws.receive_json() == {"status": "ok", "type": "type"}

            # Invalid / malicious frames return error without dropping the connection
            ws.send_json({"type": "move", "dx": 999, "dy": 0})
            assert ws.receive_json() == {"status": "error", "detail": "Invalid input message"}

            ws.send_json({"type": "exec", "cmd": "id"})
            assert ws.receive_json() == {"status": "error", "detail": "Invalid input message"}

            ws.send_text("not-json")
            assert ws.receive_json() == {"status": "error", "detail": "Invalid input message"}

            ws.send_text("{" + (" " * 1100) + "}")
            assert ws.receive_json() == {"status": "error", "detail": "Invalid input message"}

    assert commands == [
        ["xdotool", "mousemove_relative", "--", "-18", "24"],
        ["xdotool", "click", "--repeat", "2", "5"],
        ["xdotool", "click", "1"],
        ["xdotool", "key", "--clearmodifiers", "f"],
        ["xdotool", "type", "--clearmodifiers", "--delay", "12", "--", "naruto"],
        ["xdotool", "key", "--clearmodifiers", "Return"],
    ]


def test_ws_touchpad_move_on_wayland_and_error_frame(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    ok = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")

    with patch("app.services.linux_ctrl.subprocess.run", return_value=ok) as mock_run:
        with client.websocket_connect("/ws/touchpad") as ws:
            ws.send_json({"type": "move", "dx": -12, "dy": 7})
            ws.send_json({"type": "click", "button": "right"})
            assert ws.receive_json() == {"status": "ok", "type": "click"}

    assert [call.args[0] for call in mock_run.call_args_list] == [
        ["ydotool", "mousemove", "--", "-12", "7"],
        ["ydotool", "click", "0xC1"],
    ]

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=FileNotFoundError("ydotool")):
        with client.websocket_connect("/ws/touchpad") as ws:
            ws.send_json({"type": "move", "dx": 5, "dy": 5})
            assert ws.receive_json() == {
                "status": "error",
                "detail": "System command unavailable",
            }


def test_ws_touchpad_origin_guard_and_static_mount(tmp_path: Path) -> None:
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<h1>TV</h1>", encoding="utf-8")
    mounted_client = TestClient(create_app(frontend_dist_dir=dist_dir))

    # Cross-site browser origin must be rejected with 1008 Policy Violation
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with mounted_client.websocket_connect(
            "/ws/touchpad",
            headers={"origin": "https://evil.example", "host": "192.168.1.49:8000"},
        ):
            pass
    assert exc_info.value.code == 1008

    # Exact LAN same-origin succeeds even with frontend/dist mounted
    with mounted_client.websocket_connect(
        "/ws/touchpad",
        headers={"origin": "http://192.168.1.49:8000", "host": "192.168.1.49:8000"},
    ) as ws:
        ws.send_json({"type": "move", "dx": 0, "dy": 0})

    # Localhost cross-port succeeds for the Vite dev proxy (:5173 -> :8000)
    with mounted_client.websocket_connect(
        "/ws/touchpad",
        headers={"origin": "http://localhost:5173", "host": "localhost:8000"},
    ) as ws:
        ws.send_json({"type": "move", "dx": 0, "dy": 0})


def test_linux_ctrl_input_service_layer_guards() -> None:
    with pytest.raises(ValueError):
        linux_ctrl.move_pointer(True, 0)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        linux_ctrl.move_pointer(301, 0)
    with pytest.raises(ValueError):
        linux_ctrl.scroll_mouse(11)
    with pytest.raises(ValueError):
        linux_ctrl.click_mouse("extra")
    with pytest.raises(ValueError):
        linux_ctrl.press_key("Alt+F4")
    with pytest.raises(ValueError):
        linux_ctrl.type_text("bad\ntext")
