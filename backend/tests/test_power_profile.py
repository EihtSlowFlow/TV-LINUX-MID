import json
import stat
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.services import power_profile


class _FakeXfceDesktop:
    """In-memory stub for xfconf-query, gsettings, pgrep, pkill, and xset."""

    def __init__(self) -> None:
        self.xfconf: dict[tuple[str, str], str] = {
            ("xfce4-power-manager", "/xfce4-power-manager/dpms-enabled"): "true",
            ("xfce4-power-manager", "/xfce4-power-manager/blank-on-ac"): "12",
            ("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-sleep"): "15",
            ("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-off"): "20",
            ("xfce4-screensaver", "/saver/enabled"): "true",
            ("xfce4-screensaver", "/lock/enabled"): "true",
        }
        self.light_locker: dict[str, str] = {
            "lock-after-screensaver": "uint32 5",
            "late-locking": "false",
            "lock-on-suspend": "true",
        }
        self.running: set[str] = {"light-locker"}
        self.commands: list[list[str]] = []
        self.fail_writes = False

    def run(self, args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        self.commands.append(args)
        cmd = args[0]

        if cmd == "gsettings":
            if args[1] == "list-schemas":
                return subprocess.CompletedProcess(args, 0, "apps.light-locker\n", "")
            if args[1] == "list-keys":
                return subprocess.CompletedProcess(args, 0, "\n".join(self.light_locker) + "\n", "")
            if args[1] == "get":
                return subprocess.CompletedProcess(args, 0, f"{self.light_locker[args[3]]}\n", "")
            if args[1] == "set":
                if self.fail_writes:
                    return subprocess.CompletedProcess(args, 1, "", "dconf error")
                self.light_locker[args[3]] = args[4]
                return subprocess.CompletedProcess(args, 0, "", "")

        if cmd == "xfconf-query":
            channel = args[2]
            prop = args[4]
            if len(args) == 5:
                if (channel, prop) in self.xfconf:
                    return subprocess.CompletedProcess(args, 0, f"{self.xfconf[(channel, prop)]}\n", "")
                return subprocess.CompletedProcess(args, 1, "", "Property does not exist")
            if "-r" in args:
                self.xfconf.pop((channel, prop), None)
                return subprocess.CompletedProcess(args, 0, "", "")
            if "-s" in args:
                if self.fail_writes:
                    return subprocess.CompletedProcess(args, 1, "", "xfconfd error")
                self.xfconf[(channel, prop)] = args[args.index("-s") + 1]
                return subprocess.CompletedProcess(args, 0, "", "")

        if cmd == "pgrep" and args[1] == "-x":
            return subprocess.CompletedProcess(args, 0 if args[2] in self.running else 1, "777\n", "")

        if cmd == "pkill" and args[1] == "-x":
            existed = args[2] in self.running
            self.running.discard(args[2])
            return subprocess.CompletedProcess(args, 0 if existed else 1, "", "")

        if cmd == "xset":
            return subprocess.CompletedProcess(args, 0, "", "")

        raise AssertionError(f"Unexpected command: {args}")


def _set_x11(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path]:
    xdg_config = tmp_path / "config"
    sys_autostart = tmp_path / "etc-autostart"
    sys_autostart.mkdir()
    (sys_autostart / "light-locker.desktop").write_text("[Desktop Entry]\nName=Locker\n", encoding="utf-8")
    (sys_autostart / "xfce4-screensaver.desktop").write_text("[Desktop Entry]\nName=Saver\n", encoding="utf-8")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("DISPLAY", ":0.0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_config))
    return xdg_config, sys_autostart


def test_power_saving_unsupported_on_wayland_returns_501_on_post(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))

    get_resp = client.get("/api/system/power-saving")
    assert get_resp.status_code == 200
    assert get_resp.json() == {
        "status": "ok",
        "supported": False,
        "enabled": None,
        "has_backup": False,
        "active_lockers": [],
    }

    post_resp = client.post("/api/system/power-saving", json={"enabled": False})
    assert post_resp.status_code == 501


def test_power_saving_unsupported_on_x11_without_xfconf_or_gsettings(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _set_x11(monkeypatch, tmp_path)
    with patch("app.services.power_profile.shutil.which", return_value=None):
        resp = client.get("/api/system/power-saving")
    assert resp.status_code == 200
    assert resp.json()["supported"] is False
    assert resp.json()["enabled"] is None


def test_power_saving_disable_backs_up_and_restore_recovers_exact_values(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    xdg_config, sys_autostart = _set_x11(monkeypatch, tmp_path)
    desktop = _FakeXfceDesktop()

    with (
        patch("app.services.power_profile.SYSTEM_AUTOSTART_DIR", sys_autostart),
        patch("app.services.power_profile.shutil.which", side_effect=lambda name: f"/usr/bin/{name}"),
        patch("app.services.power_profile.subprocess.run", side_effect=desktop.run),
    ):
        initial = client.get("/api/system/power-saving").json()
        assert initial == {
            "status": "ok",
            "supported": True,
            "enabled": True,
            "has_backup": False,
            "active_lockers": ["light-locker"],
        }

        disabled = client.post("/api/system/power-saving", json={"enabled": False})
        assert disabled.status_code == 200
        assert disabled.json() == {
            "status": "ok",
            "supported": True,
            "enabled": False,
            "has_backup": True,
            "active_lockers": [],
        }

        backup_file = xdg_config / power_profile.BACKUP_FILENAME
        assert backup_file.is_file()
        assert stat.S_IMODE(backup_file.stat().st_mode) == 0o600
        assert desktop.xfconf[("xfce4-power-manager", "/xfce4-power-manager/dpms-enabled")] == "true"
        assert desktop.xfconf[("xfce4-power-manager", "/xfce4-power-manager/blank-on-ac")] == "0"
        assert desktop.xfconf[("xfce4-screensaver", "/lock/enabled")] == "false"
        assert desktop.light_locker["lock-after-screensaver"] == "0"
        assert (xdg_config / "autostart" / "light-locker.desktop").is_file()
        assert ["xset", "s", "off"] in desktop.commands
        assert ["xset", "dpms", "0", "0", "0"] in desktop.commands

        # An unmanaged user autostart file must not be removed during restore
        custom_desktop = xdg_config / "autostart" / "custom.desktop"
        custom_desktop.write_text("[Desktop Entry]\nName=Custom\n", encoding="utf-8")

        restored = client.post("/api/system/power-saving", json={"enabled": True})
        assert restored.status_code == 200
        assert restored.json() == {
            "status": "ok",
            "supported": True,
            "enabled": True,
            "has_backup": False,
            "active_lockers": [],
        }

        assert not backup_file.exists()
        assert desktop.xfconf[("xfce4-power-manager", "/xfce4-power-manager/blank-on-ac")] == "12"
        assert desktop.xfconf[("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-sleep")] == "15"
        assert desktop.xfconf[("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-off")] == "20"
        # Properties absent prior to disabling are reset rather than left at 0
        assert ("xfce4-power-manager", "/xfce4-power-manager/inactivity-on-ac") not in desktop.xfconf
        assert desktop.light_locker["lock-after-screensaver"] == "uint32 5"
        assert not (xdg_config / "autostart" / "light-locker.desktop").exists()
        assert custom_desktop.is_file()
        assert ["xset", "s", "on"] in desktop.commands
        assert ["xset", "dpms", "900", "900", "1200"] in desktop.commands


def test_power_saving_restore_uses_defaults_when_backup_is_all_disabled(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    xdg_config, sys_autostart = _set_x11(monkeypatch, tmp_path)
    desktop = _FakeXfceDesktop()
    desktop.running.clear()
    desktop.xfconf = {
        ("xfce4-power-manager", "/xfce4-power-manager/blank-on-ac"): "0",
        ("xfce4-screensaver", "/saver/enabled"): "false",
        ("xfce4-screensaver", "/lock/enabled"): "false",
    }
    desktop.light_locker["lock-after-screensaver"] = "uint32 0"

    xdg_config.mkdir(parents=True, exist_ok=True)
    backup_file = xdg_config / power_profile.BACKUP_FILENAME
    backup_file.write_text(
        json.dumps(
            {
                "xfconf": [
                    {
                        "channel": "xfce4-power-manager",
                        "property": "/xfce4-power-manager/blank-on-ac",
                        "type": "int",
                        "exists": True,
                        "value": "0",
                    }
                ],
                "light_locker": {"lock-after-screensaver": "uint32 0"},
            }
        ),
        encoding="utf-8",
    )

    with (
        patch("app.services.power_profile.SYSTEM_AUTOSTART_DIR", sys_autostart),
        patch("app.services.power_profile.shutil.which", side_effect=lambda name: f"/usr/bin/{name}"),
        patch("app.services.power_profile.subprocess.run", side_effect=desktop.run),
    ):
        resp = client.post("/api/system/power-saving", json={"enabled": True})

    assert resp.status_code == 200
    assert resp.json()["enabled"] is True
    assert resp.json()["has_backup"] is False
    assert not backup_file.exists()
    assert desktop.xfconf[("xfce4-power-manager", "/xfce4-power-manager/blank-on-ac")] == "10"
    assert desktop.xfconf[("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-off")] == "15"
    assert desktop.light_locker["lock-after-screensaver"] == "5"


def test_power_saving_restore_ignores_disallowed_backup_entries(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    xdg_config, sys_autostart = _set_x11(monkeypatch, tmp_path)
    desktop = _FakeXfceDesktop()
    xdg_config.mkdir(parents=True, exist_ok=True)
    (xdg_config / power_profile.BACKUP_FILENAME).write_text(
        json.dumps(
            {
                "xfconf": [
                    {
                        "channel": "xfce4-power-manager",
                        "property": "/xfce4-power-manager/blank-on-ac",
                        "type": "int",
                        "exists": True,
                        "value": "10",
                    },
                    {
                        "channel": "evil-channel",
                        "property": "/inject",
                        "type": "string",
                        "exists": True,
                        "value": "--flag",
                    },
                    {
                        "channel": "xfce4-power-manager",
                        "property": "/xfce4-power-manager/dpms-on-ac-off",
                        "type": "uint",
                        "exists": True,
                        "value": "999999",
                    },
                ],
                "light_locker": {
                    "lock-on-suspend": "true",
                    "unknown-key": "$(id)",
                },
            }
        ),
        encoding="utf-8",
    )

    with (
        patch("app.services.power_profile.SYSTEM_AUTOSTART_DIR", sys_autostart),
        patch("app.services.power_profile.shutil.which", side_effect=lambda name: f"/usr/bin/{name}"),
        patch("app.services.power_profile.subprocess.run", side_effect=desktop.run),
    ):
        resp = client.post("/api/system/power-saving", json={"enabled": True})

    assert resp.status_code == 200
    assert not any("evil-channel" in cmd or "unknown-key" in cmd or "999999" in cmd for cmd in desktop.commands)


def test_power_saving_write_failure_returns_generic_500_and_keeps_backup(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    xdg_config, sys_autostart = _set_x11(monkeypatch, tmp_path)
    desktop = _FakeXfceDesktop()
    xdg_config.mkdir(parents=True, exist_ok=True)
    backup_file = xdg_config / power_profile.BACKUP_FILENAME
    backup_file.write_text(
        json.dumps(
            {
                "xfconf": [
                    {
                        "channel": "xfce4-power-manager",
                        "property": "/xfce4-power-manager/blank-on-ac",
                        "type": "int",
                        "exists": True,
                        "value": "10",
                    }
                ],
                "light_locker": {},
            }
        ),
        encoding="utf-8",
    )
    desktop.fail_writes = True

    with (
        patch("app.services.power_profile.SYSTEM_AUTOSTART_DIR", sys_autostart),
        patch("app.services.power_profile.shutil.which", side_effect=lambda name: f"/usr/bin/{name}"),
        patch("app.services.power_profile.subprocess.run", side_effect=desktop.run),
    ):
        resp = client.post("/api/system/power-saving", json={"enabled": True})

    assert resp.status_code == 500
    assert resp.json() == {"detail": "System command failed"}
    assert "xfconfd" not in resp.text
    assert backup_file.is_file()


@pytest.mark.parametrize("payload", [{}, {"enabled": "invalid"}, {"enabled": True, "extra": 1}])
def test_power_saving_rejects_invalid_payloads(client: TestClient, payload: dict[str, object]) -> None:
    assert client.post("/api/system/power-saving", json=payload).status_code == 422

