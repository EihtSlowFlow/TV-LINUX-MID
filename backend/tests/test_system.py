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


@pytest.mark.parametrize("route", ["/api/system/suspend", "/api/system/poweroff"])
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

