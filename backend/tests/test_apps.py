import os
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


def test_list_apps_returns_configured_platforms(client: TestClient) -> None:
    response = client.get("/api/apps")
    assert response.status_code == 200

    body = response.json()
    assert body["status"] == "ok"
    assert "browser_bin" not in body
    assert "profile_dir" not in body

    ids = [entry["id"] for entry in body["apps"]]
    assert ids == ["netflix", "youtube", "crunchyroll", "spotify"]
    for entry in body["apps"]:
        assert set(entry.keys()) == {"id", "name", "url", "color"}
        assert entry["url"].startswith("https://")


@pytest.mark.parametrize("pkill_returncode", [0, 1])
def test_launch_allowlisted_app_runs_pkill_and_popen(
    client: TestClient,
    pkill_returncode: int,
) -> None:
    expected_profile = os.path.normpath(os.path.expanduser("~/.tv-profile"))
    completed = subprocess.CompletedProcess(
        args=["pkill", "-f", expected_profile],
        returncode=pkill_returncode,
        stdout="",
        stderr="",
    )

    with (
        patch("app.services.linux_ctrl.subprocess.run", return_value=completed) as mock_run,
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()) as mock_popen,
    ):
        response = client.post("/api/apps/netflix")

    assert response.status_code == 200
    assert response.json() == {"status": "launched", "app_id": "netflix"}

    mock_run.assert_called_once()
    run_args, run_kwargs = mock_run.call_args
    assert run_args[0] == ["pkill", "-f", expected_profile]
    assert run_kwargs["shell"] is False
    assert run_kwargs["check"] is False

    mock_popen.assert_called_once()
    popen_args, popen_kwargs = mock_popen.call_args
    assert popen_args[0] == [
        "google-chrome",
        f"--user-data-dir={expected_profile}",
        "--app=https://www.netflix.com",
        "--start-fullscreen",
    ]
    assert popen_kwargs["shell"] is False
    assert popen_kwargs["start_new_session"] is True
    assert popen_kwargs["stdin"] is subprocess.DEVNULL
    assert popen_kwargs["stdout"] is subprocess.DEVNULL
    assert popen_kwargs["stderr"] is subprocess.DEVNULL


@pytest.mark.parametrize("bad_id", ["nonexistent", "netflix;whoami", "$(id)", "youtube|cat"])
def test_launch_unknown_or_malicious_app_id_returns_404(client: TestClient, bad_id: str) -> None:
    with patch("app.services.linux_ctrl.open_platform") as mock_open:
        response = client.post(f"/api/apps/{bad_id}")

    assert response.status_code == 404
    assert response.json() == {"detail": "App not found"}
    mock_open.assert_not_called()


def test_launch_app_ignores_arbitrary_url_in_request_body(client: TestClient) -> None:
    with patch("app.services.linux_ctrl.open_platform") as mock_open:
        response = client.post("/api/apps/youtube", json={"url": "https://evil.example"})

    assert response.status_code == 200
    mock_open.assert_called_once_with(
        "google-chrome",
        "~/.tv-profile",
        "https://www.youtube.com",
    )


def test_launch_app_returns_500_without_leaking_binary_when_missing(client: TestClient) -> None:
    completed = subprocess.CompletedProcess(args=["pkill"], returncode=1, stdout="", stderr="")
    with (
        patch("app.services.linux_ctrl.subprocess.run", return_value=completed),
        patch(
            "app.services.linux_ctrl.subprocess.Popen",
            side_effect=FileNotFoundError("/usr/bin/google-chrome"),
        ),
    ):
        response = client.post("/api/apps/spotify")

    assert response.status_code == 500
    assert response.json() == {"detail": "System command unavailable"}
    assert "google-chrome" not in response.text


def test_apps_endpoints_return_generic_500_when_config_missing(
    client: TestClient,
    tmp_path: Path,
) -> None:
    missing_path = tmp_path / "missing-apps.json"
    with patch("app.services.linux_ctrl.DEFAULT_CONFIG_PATH", missing_path):
        list_response = client.get("/api/apps")
        launch_response = client.post("/api/apps/netflix")

    for response in (list_response, launch_response):
        assert response.status_code == 500
        assert response.json() == {"detail": "Server configuration error"}
        assert str(missing_path) not in response.text

