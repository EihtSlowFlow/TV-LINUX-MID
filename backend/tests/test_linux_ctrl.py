import json
import os
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.services import linux_ctrl
from app.services.linux_ctrl import (
    CommandExecutionError,
    CommandNotFoundError,
    ConfigError,
)


def _write_config(tmp_path: Path, payload: dict[str, object]) -> Path:
    config_file = tmp_path / "apps.json"
    config_file.write_text(json.dumps(payload), encoding="utf-8")
    return config_file


def test_load_default_apps_config() -> None:
    config = linux_ctrl.load_apps_config()
    assert config.browser_bin == "google-chrome"
    assert config.profile_dir == "~/.tv-profile"
    assert [entry.id for entry in config.apps] == ["netflix", "youtube", "crunchyroll", "spotify"]


def test_get_app_by_id_found_and_missing() -> None:
    netflix = linux_ctrl.get_app_by_id("netflix")
    assert netflix is not None
    assert netflix.url == "https://www.netflix.com"
    assert linux_ctrl.get_app_by_id("unknown") is None


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "javascript:alert(1)",
        "ftp://example.com",
        "https://",
        "https://example.com/path with spaces",
        "",
    ],
)
def test_load_apps_config_rejects_invalid_urls(tmp_path: Path, bad_url: str) -> None:
    config_file = _write_config(
        tmp_path,
        {
            "browser_bin": "google-chrome",
            "profile_dir": "~/.tv-profile",
            "apps": [{"id": "bad", "name": "Bad", "url": bad_url, "color": "#112233"}],
        },
    )
    with pytest.raises(ConfigError):
        linux_ctrl.load_apps_config(config_file)


def test_load_apps_config_rejects_duplicate_ids(tmp_path: Path) -> None:
    config_file = _write_config(
        tmp_path,
        {
            "browser_bin": "google-chrome",
            "profile_dir": "~/.tv-profile",
            "apps": [
                {"id": "dup", "name": "One", "url": "https://one.example", "color": "#111111"},
                {"id": "dup", "name": "Two", "url": "https://two.example", "color": "#222222"},
            ],
        },
    )
    with pytest.raises(ConfigError):
        linux_ctrl.load_apps_config(config_file)


@pytest.mark.parametrize("bad_browser", ["", "--flag", "google-chrome --evil", "chrome\nwhoami"])
def test_load_apps_config_rejects_invalid_browser_bin(tmp_path: Path, bad_browser: str) -> None:
    config_file = _write_config(
        tmp_path,
        {
            "browser_bin": bad_browser,
            "profile_dir": "~/.tv-profile",
            "apps": [],
        },
    )
    with pytest.raises(ConfigError):
        linux_ctrl.load_apps_config(config_file)


@pytest.mark.parametrize("bad_profile", ["", "   ", "/", "~", "/home", "/tmp", "relative-dir"])
def test_resolve_profile_dir_rejects_unsafe_paths(bad_profile: str) -> None:
    with pytest.raises(ConfigError):
        linux_ctrl.resolve_profile_dir(bad_profile)


def test_load_apps_config_rejects_malformed_json(tmp_path: Path) -> None:
    bad_file = tmp_path / "apps.json"
    bad_file.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ConfigError):
        linux_ctrl.load_apps_config(bad_file)


def test_open_platform_kills_previous_profile_before_spawning_browser() -> None:
    call_order: list[str] = []
    expected_profile = os.path.normpath(os.path.expanduser("~/.tv-profile"))

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        call_order.append("pkill")
        assert args == ["pkill", "-f", expected_profile]
        assert kwargs["shell"] is False
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    def fake_popen(args: list[str], **kwargs: object) -> MagicMock:
        call_order.append("popen")
        assert args == [
            "chromium",
            f"--user-data-dir={expected_profile}",
            "--app=https://open.spotify.com",
            "--start-fullscreen",
        ]
        assert kwargs["shell"] is False
        assert kwargs["start_new_session"] is True
        return MagicMock()

    with (
        patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run),
        patch("app.services.linux_ctrl.subprocess.Popen", side_effect=fake_popen),
    ):
        linux_ctrl.open_platform("chromium", "~/.tv-profile", "https://open.spotify.com")

    assert call_order == ["pkill", "popen"]


def test_open_platform_raises_when_pkill_missing() -> None:
    with patch(
        "app.services.linux_ctrl.subprocess.run",
        side_effect=FileNotFoundError("pkill"),
    ):
        with pytest.raises(CommandNotFoundError):
            linux_ctrl.open_platform("google-chrome", "~/.tv-profile", "https://www.netflix.com")


def test_open_platform_raises_execution_error_on_popen_oserror() -> None:
    completed = subprocess.CompletedProcess(args=["pkill"], returncode=1, stdout="", stderr="")
    with (
        patch("app.services.linux_ctrl.subprocess.run", return_value=completed),
        patch("app.services.linux_ctrl.subprocess.Popen", side_effect=OSError("Permission denied")),
    ):
        with pytest.raises(CommandExecutionError):
            linux_ctrl.open_platform("google-chrome", "~/.tv-profile", "https://www.netflix.com")


def test_open_platform_continues_when_pkill_exits_unexpectedly() -> None:
    completed = subprocess.CompletedProcess(args=["pkill"], returncode=2, stdout="", stderr="err")
    with (
        patch("app.services.linux_ctrl.subprocess.run", return_value=completed),
        patch("app.services.linux_ctrl.subprocess.Popen", return_value=MagicMock()) as mock_popen,
    ):
        linux_ctrl.open_platform("google-chrome", "~/.tv-profile", "https://www.netflix.com")

    mock_popen.assert_called_once()


def test_open_platform_validates_arguments_directly() -> None:
    with pytest.raises(ConfigError):
        linux_ctrl.open_platform("google-chrome", "~/.tv-profile", "file:///etc/passwd")

    with pytest.raises(ConfigError):
        linux_ctrl.open_platform("--evil", "~/.tv-profile", "https://www.netflix.com")

    with pytest.raises(ConfigError):
        linux_ctrl.open_platform("google-chrome", "~", "https://www.netflix.com")


def test_adjust_volume_rejects_disallowed_delta_directly() -> None:
    with pytest.raises(ValueError):
        linux_ctrl.adjust_volume("+50%")


def test_detect_session_type(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("XDG_SESSION_TYPE", raising=False)
    assert linux_ctrl.detect_session_type() == "unknown"

    monkeypatch.setenv("DISPLAY", ":0")
    assert linux_ctrl.detect_session_type() == "x11"

    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert linux_ctrl.detect_session_type() == "wayland"


def test_get_profile_pids_excludes_own_pid_and_junk() -> None:
    own_pid = os.getpid()
    completed = subprocess.CompletedProcess(
        args=["pgrep"],
        returncode=0,
        stdout=f"{own_pid}\n1024\nnot-a-pid\n2048\n",
        stderr="",
    )
    with patch("app.services.linux_ctrl.subprocess.run", return_value=completed):
        pids = linux_ctrl.get_profile_pids("~/.tv-profile")

    assert pids == ["1024", "2048"]


def test_focus_platform_stops_probing_missing_kdotool_and_falls_back_to_xwayland(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("DISPLAY", ":1")
    seen: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(args)
        if args[0] == "kdotool":
            raise FileNotFoundError("kdotool")
        if args == ["xdotool", "search", "--onlyvisible", "--pid", "100"]:
            return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="")
        if args == ["xdotool", "search", "--onlyvisible", "--pid", "200"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="555\n", stderr="")
        if args == ["xdotool", "windowactivate", "555"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        assert linux_ctrl.focus_platform("~/.tv-profile", pids=["100", "200", "300"]) is True

    # Missing kdotool must only be attempted once before moving on to XWayland fallback
    assert sum(1 for cmd in seen if cmd[0] == "kdotool") == 1


@pytest.mark.parametrize(
    "bad_template",
    [
        "https://www.youtube.com/results",
        "https://www.youtube.com/results?q={query}&x={query}",
        "https://{query}.evil.example/search",
        "javascript:alert('{query}')",
        "https://example.com/search?q={query} bad",
    ],
)
def test_load_apps_config_rejects_invalid_search_url(tmp_path: Path, bad_template: str) -> None:
    config_file = _write_config(
        tmp_path,
        {
            "browser_bin": "google-chrome",
            "profile_dir": "~/.tv-profile",
            "apps": [
                {
                    "id": "yt",
                    "name": "YouTube",
                    "url": "https://www.youtube.com",
                    "search_url": bad_template,
                    "color": "#FF0000",
                }
            ],
        },
    )
    with pytest.raises(ConfigError):
        linux_ctrl.load_apps_config(config_file)

