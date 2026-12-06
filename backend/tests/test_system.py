import subprocess
from unittest.mock import patch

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

