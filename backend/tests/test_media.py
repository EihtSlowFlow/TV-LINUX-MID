import subprocess
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    ("route", "expected_action", "expected_cmd"),
    [
        ("/api/media/play-pause", "play-pause", ["playerctl", "play-pause"]),
        ("/api/media/next", "next", ["playerctl", "next"]),
        ("/api/media/prev", "prev", ["playerctl", "previous"]),
        ("/api/media/mute", "mute", ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"]),
    ],
)
def test_media_action_endpoints(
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


@pytest.mark.parametrize("delta", ["+5%", "-5%", "+10%", "-10%"])
def test_volume_accepts_allowlisted_deltas(client: TestClient, delta: str) -> None:
    expected_cmd = ["pactl", "set-sink-volume", "@DEFAULT_SINK@", delta]
    completed = subprocess.CompletedProcess(args=expected_cmd, returncode=0, stdout="", stderr="")
    with patch("app.services.linux_ctrl.subprocess.run", return_value=completed) as mock_run:
        response = client.post("/api/media/volume", json={"delta": delta})

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "action": "volume", "delta": delta}

    mock_run.assert_called_once()
    args, kwargs = mock_run.call_args
    assert args[0] == expected_cmd
    assert kwargs["shell"] is False
    assert kwargs["check"] is True


@pytest.mark.parametrize(
    "payload",
    [
        {"delta": "+50%"},
        {"delta": "-100%"},
        {"delta": "5%"},
        {"delta": "+0%"},
        {"delta": "+5%; id"},
        {"delta": ""},
        {"delta": 5},
        {},
        {"delta": "+5%", "extra": "forbidden"},
    ],
)
def test_volume_rejects_invalid_payloads(client: TestClient, payload: dict[str, object]) -> None:
    response = client.post("/api/media/volume", json=payload)
    assert response.status_code == 422


def test_media_missing_binary_returns_500(client: TestClient) -> None:
    with patch(
        "app.services.linux_ctrl.subprocess.run",
        side_effect=FileNotFoundError("playerctl"),
    ):
        response = client.post("/api/media/play-pause")

    assert response.status_code == 500
    assert response.json() == {"detail": "System command unavailable"}
    assert "playerctl" not in response.text


def test_media_nonzero_exit_does_not_leak_stderr(client: TestClient) -> None:
    error = subprocess.CalledProcessError(
        returncode=1,
        cmd=["playerctl", "next"],
        stderr="No players found at /run/user/1000/bus",
    )
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=error):
        response = client.post("/api/media/next")

    assert response.status_code == 500
    assert response.json() == {"detail": "System command failed"}
    assert "/run/user/1000" not in response.text


def test_volume_timeout_returns_500(client: TestClient) -> None:
    error = subprocess.TimeoutExpired(cmd=["pactl"], timeout=5)
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=error):
        response = client.post("/api/media/volume", json={"delta": "+5%"})

    assert response.status_code == 500
    assert response.json() == {"detail": "System command failed"}

