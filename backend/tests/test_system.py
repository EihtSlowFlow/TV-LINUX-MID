import json
import os
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    ("route", "expected_action", "expected_cmd"),
    [
        ("/api/system/suspend", "suspend", ["systemctl", "suspend"]),
        ("/api/system/poweroff", "poweroff", ["systemctl", "poweroff"]),
    ],
)
def test_system_power_endpoints(
    client: TestClient,
    route: str,
    expected_action: str,
    expected_cmd: list[str],
) -> None:
    completed = subprocess.CompletedProcess(args=expected_cmd, returncode=0, stdout="", stderr="")
    with patch("app.services.linux_ctrl.subprocess.run", return_value=completed) as mock_run:
        response = client.post(route)

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "action": expected_action}

    mock_run.assert_called_once()
    args, kwargs = mock_run.call_args
    assert args[0] == expected_cmd
    assert kwargs["shell"] is False
    assert kwargs["check"] is True


@pytest.mark.parametrize(
    "route",
    [
        "/api/system/browser",
        "/api/system/standby",
        "/api/system/wake",
        "/api/system/suspend",
        "/api/system/poweroff",
    ],
)
def test_system_power_endpoints_reject_get(client: TestClient, route: str) -> None:
    response = client.get(route)
    assert response.status_code == 405


def test_system_missing_binary_returns_500(client: TestClient) -> None:
    with patch(
        "app.services.linux_ctrl.subprocess.run",
        side_effect=FileNotFoundError("systemctl"),
    ):
        response = client.post("/api/system/suspend")

    assert response.status_code == 500
    assert response.json() == {"detail": "System command unavailable"}


def test_system_nonzero_exit_does_not_leak_stderr(client: TestClient) -> None:
    error = subprocess.CalledProcessError(
        returncode=1,
        cmd=["systemctl", "poweroff"],
        stderr="Interactive authentication required for /org/freedesktop/login1",
    )
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=error):
        response = client.post("/api/system/poweroff")

    assert response.status_code == 500
    assert response.json() == {"detail": "System command failed"}
    assert "login1" not in response.text


def test_standby_and_wake_on_wayland(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    commands: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        commands.append(args)
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        standby_resp = client.post("/api/system/standby")
        assert standby_resp.status_code == 200
        assert standby_resp.json() == {"status": "ok", "action": "standby"}
        assert commands[0] == ["playerctl", "pause"]
        assert commands[1][0:2] == ["pkill", "-f"]
        assert commands[2] == ["kscreen-doctor", "--dpms", "off"]
        assert client.get("/api/apps").json()["screen_asleep"] is True

        commands.clear()
        wake_resp = client.post("/api/system/wake")
        assert wake_resp.status_code == 200
        assert wake_resp.json() == {"status": "ok", "action": "wake"}
        assert commands == [["kscreen-doctor", "--dpms", "on"]]
        assert client.get("/api/apps").json()["screen_asleep"] is False


def test_standby_and_wake_on_x11_tolerates_missing_playerctl(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    commands: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        commands.append(args)
        if args[0] == "playerctl":
            raise FileNotFoundError("playerctl")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        assert client.post("/api/system/standby").status_code == 200
        assert ["xset", "dpms", "force", "off"] in commands

        commands.clear()
        assert client.post("/api/system/wake").status_code == 200
        assert commands == [
            ["xset", "dpms", "force", "on"],
            ["xset", "s", "reset"],
        ]


def test_wake_missing_display_binary_returns_500_without_leaking_name(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    with patch(
        "app.services.linux_ctrl.subprocess.run",
        side_effect=FileNotFoundError("kscreen-doctor"),
    ):
        response = client.post("/api/system/wake")

    assert response.status_code == 500
    assert response.json() == {"detail": "System command unavailable"}
    assert "kscreen-doctor" not in response.text


def test_wake_without_graphical_session_returns_500(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("XDG_SESSION_TYPE", raising=False)

    response = client.post("/api/system/wake")
    assert response.status_code == 500
    assert response.json() == {"detail": "System command failed"}


def test_open_full_browser_clears_active_app_wakes_display_and_launches_normal_window(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    expected_profile = os.path.normpath(os.path.expanduser("~/.tv-profile"))
    commands: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        commands.append(args)
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    with (
        patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run),
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()) as mock_popen,
    ):
        assert client.post("/api/apps/netflix").status_code == 200
        assert client.post("/api/system/standby").status_code == 200
        commands.clear()
        mock_popen.reset_mock()

        resp = client.post("/api/system/browser")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "action": "browser"}
    assert ["kscreen-doctor", "--dpms", "on"] in commands
    assert ["pkill", "-f", expected_profile] in commands
    mock_popen.assert_called_once()
    popen_cmd = mock_popen.call_args.args[0]
    assert popen_cmd == [
        "google-chrome",
        f"--user-data-dir={expected_profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--start-maximized",
    ]
    assert mock_popen.call_args.kwargs["shell"] is False
    assert mock_popen.call_args.kwargs["start_new_session"] is True

    apps_state = client.get("/api/apps").json()
    assert apps_state["active_app_id"] is None
    assert apps_state["screen_asleep"] is False


def test_open_full_browser_missing_binary_returns_generic_500(client: TestClient) -> None:
    ok = subprocess.CompletedProcess(args=["pkill"], returncode=1, stdout="", stderr="")
    with (
        patch("app.services.linux_ctrl.subprocess.run", return_value=ok),
        patch(
            "app.services.linux_ctrl.subprocess.Popen",
            side_effect=FileNotFoundError("/usr/bin/google-chrome"),
        ),
    ):
        resp = client.post("/api/system/browser")

    assert resp.status_code == 500
    assert resp.json() == {"detail": "System command unavailable"}
    assert "google-chrome" not in resp.text


def _write_temp_apps_config(tmp_path: Path, *, preset: str = "auto", extra: dict[str, object] | None = None) -> Path:
    data: dict[str, object] = {
        "browser_bin": "google-chrome",
        "profile_dir": "~/.tv-profile",
        "performance_preset": preset,
        "apps": [
            {
                "id": "netflix",
                "name": "Netflix",
                "url": "https://www.netflix.com",
                "color": "#E50914",
            },
            {
                "id": "youtube",
                "name": "YouTube",
                "url": "https://www.youtube.com",
                "color": "#FF0000",
            },
            {
                "id": "spotify",
                "name": "Spotify",
                "url": "https://open.spotify.com",
                "color": "#1DB954",
            },
        ],
    }
    if extra:
        data.update(extra)
    cfg = tmp_path / "apps.json"
    cfg.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return cfg


def test_get_and_post_performance_preset_persists_atomically(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    cfg = _write_temp_apps_config(tmp_path, preset="auto", extra={"max_open_apps": 5})

    with (
        patch("app.services.linux_ctrl.DEFAULT_CONFIG_PATH", cfg),
        patch("app.services.linux_ctrl.shutil.which", return_value="/usr/bin/xdotool"),
        patch("app.services.memory_profile.get_total_ram_mb", return_value=3892),
    ):
        initial = client.get("/api/system/performance")
        assert initial.status_code == 200
        assert initial.json() == {
            "status": "ok",
            "configured_mode": "auto",
            "preset": "balanced",
            "max_open_apps": 5,
            "total_ram_mb": 3892,
            "persistent_windows": True,
            "open_app_ids": [],
        }

        updated = client.post("/api/system/performance", json={"mode": "performance"})
        assert updated.status_code == 200
        assert updated.json() == {
            "status": "ok",
            "configured_mode": "performance",
            "preset": "performance",
            "max_open_apps": 4,
            "total_ram_mb": 3892,
            "persistent_windows": True,
            "open_app_ids": [],
        }

    saved = json.loads(cfg.read_text(encoding="utf-8"))
    assert saved["performance_preset"] == "performance"
    assert "max_open_apps" not in saved
    assert saved["browser_bin"] == "google-chrome"
    assert saved["profile_dir"] == "~/.tv-profile"
    assert [entry["id"] for entry in saved["apps"]] == ["netflix", "youtube", "spotify"]
    assert list(tmp_path.glob("*.tmp")) == []


def test_post_performance_rejects_invalid_payload(client: TestClient) -> None:
    assert client.post("/api/system/performance", json={"mode": "turbo"}).status_code == 422
    assert client.post("/api/system/performance", json={"mode": "eco", "extra": 1}).status_code == 422
    assert client.post("/api/system/performance", json={}).status_code == 422


def test_post_performance_downgrade_evicts_oldest_warm_windows(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    cfg = _write_temp_apps_config(tmp_path, preset="performance")
    expected_profile = os.path.normpath(os.path.expanduser("~/.tv-profile"))
    closed_windows: list[str] = []

    windows_by_pattern = {
        r"^www\.netflix\.com(_|$)": ("101", "5001"),
        r"^www\.youtube\.com(_|$)": ("102", "5001"),
        r"^open\.spotify\.com(_|$)": ("103", "5001"),
    }

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        if args == ["pkill", "-f", expected_profile]:
            return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="")
        if args == ["pgrep", "-f", expected_profile]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="5001\n", stderr="")
        if args == ["playerctl", "pause"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")
        if args[:4] == ["xdotool", "search", "--onlyvisible", "--classname"]:
            entry = windows_by_pattern.get(args[4])
            if entry:
                return subprocess.CompletedProcess(args=args, returncode=0, stdout=f"{entry[0]}\n", stderr="")
            return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="")
        if args[:2] == ["xdotool", "getwindowpid"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="5001\n", stderr="")
        if args[:2] == ["xdotool", "windowclose"]:
            closed_windows.append(args[2])
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    with (
        patch("app.services.linux_ctrl.DEFAULT_CONFIG_PATH", cfg),
        patch("app.services.linux_ctrl.shutil.which", return_value="/usr/bin/xdotool"),
        patch("app.services.memory_profile.get_total_ram_mb", return_value=8192),
        patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run),
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()),
    ):
        assert client.post("/api/apps/netflix").status_code == 200
        # Empty map until spawned windows exist
        windows_by_pattern.pop(r"^www\.youtube\.com(_|$)")
        windows_by_pattern.pop(r"^open\.spotify\.com(_|$)")
        assert client.post("/api/apps/youtube").status_code == 200
        assert client.post("/api/apps/spotify").status_code == 200

        windows_by_pattern[r"^www\.youtube\.com(_|$)"] = ("102", "5001")
        windows_by_pattern[r"^open\.spotify\.com(_|$)"] = ("103", "5001")

        resp = client.post("/api/system/performance", json={"mode": "eco"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["preset"] == "eco"
    assert body["max_open_apps"] == 1
    assert body["persistent_windows"] is False
    assert body["open_app_ids"] == ["spotify"]
    assert closed_windows == ["101", "102"]


