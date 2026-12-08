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
    assert body["active_app_id"] is None
    assert body["screen_asleep"] is False
    assert "browser_bin" not in body
    assert "profile_dir" not in body

    ids = [entry["id"] for entry in body["apps"]]
    assert ids == ["netflix", "youtube", "crunchyroll", "spotify"]
    for entry in body["apps"]:
        assert set(entry.keys()) == {"id", "name", "url", "search_url", "color"}
        assert entry["url"].startswith("https://")
        assert "{query}" in entry["search_url"]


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


def test_relaunching_active_app_focuses_on_x11_without_restarting(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")

    expected_profile = os.path.normpath(os.path.expanduser("~/.tv-profile"))
    commands_seen: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        commands_seen.append(args)
        if args == ["pkill", "-f", expected_profile]:
            return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="")
        if args == ["pgrep", "-f", expected_profile]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="4242\n", stderr="")
        if args == ["xdotool", "search", "--onlyvisible", "--pid", "4242"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="99001\n", stderr="")
        if args == ["xdotool", "windowactivate", "99001"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    with (
        patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run),
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()) as mock_popen,
    ):
        first = client.post("/api/apps/youtube")
        second = client.post("/api/apps/youtube")

    assert first.status_code == 200
    assert first.json() == {"status": "launched", "app_id": "youtube"}
    assert second.status_code == 200
    assert second.json() == {"status": "focused", "app_id": "youtube"}
    mock_popen.assert_called_once()
    assert commands_seen.count(["pkill", "-f", expected_profile]) == 1


def test_relaunching_active_app_returns_already_running_when_focus_unavailable(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")

    expected_profile = os.path.normpath(os.path.expanduser("~/.tv-profile"))

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if args[0] == "pkill":
            return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="")
        if args == ["pgrep", "-f", expected_profile]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="5150\n", stderr="")
        if args[0] == "kdotool":
            raise FileNotFoundError("kdotool")
        raise AssertionError(f"Unexpected command: {args}")

    with (
        patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run),
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()) as mock_popen,
    ):
        assert client.post("/api/apps/netflix").json()["status"] == "launched"
        second = client.post("/api/apps/netflix")

    assert second.status_code == 200
    assert second.json() == {"status": "already_running", "app_id": "netflix"}
    mock_popen.assert_called_once()


def test_force_query_param_relaunches_active_app(client: TestClient) -> None:
    completed = subprocess.CompletedProcess(args=["pkill"], returncode=0, stdout="", stderr="")
    with (
        patch("app.services.linux_ctrl.subprocess.run", return_value=completed) as mock_run,
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()) as mock_popen,
    ):
        assert client.post("/api/apps/spotify").json() == {"status": "launched", "app_id": "spotify"}
        forced = client.post("/api/apps/spotify?force=true")

    assert forced.status_code == 200
    assert forced.json() == {"status": "launched", "app_id": "spotify"}
    assert mock_popen.call_count == 2
    assert mock_run.call_count == 2


def test_active_app_relaunches_if_browser_process_closed_manually(client: TestClient) -> None:
    expected_profile = os.path.normpath(os.path.expanduser("~/.tv-profile"))

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if args[0] == "pkill":
            return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="")
        if args == ["pgrep", "-f", expected_profile]:
            return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    with (
        patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run),
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()) as mock_popen,
    ):
        assert client.post("/api/apps/crunchyroll").json()["status"] == "launched"
        second = client.post("/api/apps/crunchyroll")

    assert second.status_code == 200
    assert second.json() == {"status": "launched", "app_id": "crunchyroll"}
    assert mock_popen.call_count == 2


def test_list_apps_tracks_and_clears_active_app_id(client: TestClient) -> None:
    expected_profile = os.path.normpath(os.path.expanduser("~/.tv-profile"))
    browser_alive = True

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if args[0] == "pkill":
            return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="")
        if args == ["pgrep", "-f", expected_profile]:
            return subprocess.CompletedProcess(
                args=args,
                returncode=0 if browser_alive else 1,
                stdout="7777\n" if browser_alive else "",
                stderr="",
            )
        raise AssertionError(f"Unexpected command: {args}")

    with (
        patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run),
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()),
    ):
        client.post("/api/apps/netflix")
        alive_body = client.get("/api/apps").json()
        assert alive_body["active_app_id"] == "netflix"

        browser_alive = False
        closed_body = client.get("/api/apps").json()
        assert closed_body["active_app_id"] is None


def test_launching_app_while_screen_asleep_wakes_display(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    seen: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(args)
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    with (
        patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run),
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()),
    ):
        assert client.post("/api/system/standby").status_code == 200
        assert client.get("/api/apps").json()["screen_asleep"] is True

        seen.clear()
        response = client.post("/api/apps/netflix")
        assert response.status_code == 200
        assert ["kscreen-doctor", "--dpms", "on"] in seen
        assert client.get("/api/apps").json()["screen_asleep"] is False


def test_failed_switch_clears_previous_active_app(client: TestClient) -> None:
    pkill_ok = subprocess.CompletedProcess(args=["pkill"], returncode=0, stdout="", stderr="")
    with (
        patch("app.services.linux_ctrl.subprocess.run", return_value=pkill_ok),
        patch(
            "app.services.linux_ctrl.subprocess.Popen",
            side_effect=[MagicMock(), FileNotFoundError("google-chrome")],
        ),
    ):
        assert client.post("/api/apps/netflix").status_code == 200
        assert client.post("/api/apps/spotify").status_code == 500

    assert client.get("/api/apps").json()["active_app_id"] is None


@pytest.mark.parametrize(
    ("app_id", "raw_query", "expected_query", "expected_url"),
    [
        (
            "spotify",
            "  Motor Psico  ",
            "Motor Psico",
            "https://open.spotify.com/search/Motor%20Psico",
        ),
        (
            "youtube",
            "canción ñ/a&b#c",
            "canción ñ/a&b#c",
            "https://www.youtube.com/results?search_query=canci%C3%B3n%20%C3%B1%2Fa%26b%23c",
        ),
        (
            "crunchyroll",
            "one piece",
            "one piece",
            "https://www.crunchyroll.com/search?q=one%20piece",
        ),
        (
            "netflix",
            "dark",
            "dark",
            "https://www.netflix.com/search?q=dark",
        ),
    ],
)
def test_search_app_launches_encoded_url_and_marks_active(
    client: TestClient,
    app_id: str,
    raw_query: str,
    expected_query: str,
    expected_url: str,
) -> None:
    expected_profile = os.path.normpath(os.path.expanduser("~/.tv-profile"))

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        if args == ["pkill", "-f", expected_profile]:
            return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="")
        if args == ["pgrep", "-f", expected_profile]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="1234\n", stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    with (
        patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run),
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()) as mock_popen,
    ):
        resp = client.post(f"/api/apps/{app_id}/search", json={"query": raw_query})
        assert resp.status_code == 200
        assert resp.json() == {"status": "launched", "app_id": app_id, "query": expected_query}
        assert mock_popen.call_args.args[0] == [
            "google-chrome",
            f"--user-data-dir={expected_profile}",
            f"--app={expected_url}",
            "--start-fullscreen",
        ]
        assert client.get("/api/apps").json()["active_app_id"] == app_id


def test_search_unknown_app_returns_404(client: TestClient) -> None:
    resp = client.post("/api/apps/nonexistent/search", json={"query": "test"})
    assert resp.status_code == 404
    assert resp.json() == {"detail": "App not found"}


def test_search_app_without_template_returns_400(client: TestClient, tmp_path: Path) -> None:
    custom_cfg = tmp_path / "apps.json"
    custom_cfg.write_text(
        '{"browser_bin":"google-chrome","profile_dir":"~/.tv-profile",'
        '"apps":[{"id":"pluto","name":"Pluto TV","url":"https://pluto.tv","color":"#112233"}]}',
        encoding="utf-8",
    )
    with patch("app.services.linux_ctrl.DEFAULT_CONFIG_PATH", custom_cfg):
        assert client.get("/api/apps").status_code == 200
        resp = client.post("/api/apps/pluto/search", json={"query": "news"})
    assert resp.status_code == 400
    assert resp.json() == {"detail": "Search is not configured for this app"}


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"query": ""},
        {"query": "    "},
        {"query": "x" * 201},
        {"query": "line1\nline2"},
        {"query": "null\x00byte"},
        {"query": "ok", "url": "https://evil.example"},
    ],
)
def test_search_app_rejects_invalid_queries(
    client: TestClient,
    payload: dict[str, object],
) -> None:
    assert client.post("/api/apps/youtube/search", json=payload).status_code == 422


def test_search_app_wakes_display_if_asleep(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    seen: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(args)
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    with (
        patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run),
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()),
    ):
        assert client.post("/api/system/standby").status_code == 200
        seen.clear()
        resp = client.post("/api/apps/spotify/search", json={"query": "Motor Psico"})
        assert resp.status_code == 200
        assert ["kscreen-doctor", "--dpms", "on"] in seen
        assert client.get("/api/apps").json()["screen_asleep"] is False

