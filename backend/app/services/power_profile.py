import json
import logging
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from app.services.linux_ctrl import (
    COMMAND_TIMEOUT_SECONDS,
    CommandExecutionError,
    LinuxControlError,
    detect_session_type,
)

logger = logging.getLogger(__name__)

# Shared format and marker with deploy/install.sh (--tv-mode / --restore-tv-mode)
BACKUP_FILENAME = "tv-remote-power-backup.json"
TV_MODE_MARKER = "# Managed by Linux TV Remote (--tv-mode)"
SYSTEM_AUTOSTART_DIR = Path("/etc/xdg/autostart")
LOCKER_AUTOSTART_ENTRIES: tuple[tuple[str, str], ...] = (
    ("light-locker.desktop", "Screen Locker"),
    ("xfce4-screensaver.desktop", "Screensaver"),
)

# (channel, property, xfconf_type, tv_mode_value)
XFCONF_TARGETS: tuple[tuple[str, str, str, str], ...] = (
    # Keep DPMS enabled so 'Reposo TV' (xset dpms force off) continues working
    ("xfce4-power-manager", "/xfce4-power-manager/dpms-enabled", "bool", "true"),
    ("xfce4-power-manager", "/xfce4-power-manager/blank-on-ac", "int", "0"),
    ("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-sleep", "uint", "0"),
    ("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-off", "uint", "0"),
    ("xfce4-power-manager", "/xfce4-power-manager/inactivity-on-ac", "uint", "0"),
    ("xfce4-power-manager", "/xfce4-power-manager/blank-on-battery", "int", "0"),
    ("xfce4-power-manager", "/xfce4-power-manager/dpms-on-battery-sleep", "uint", "0"),
    ("xfce4-power-manager", "/xfce4-power-manager/dpms-on-battery-off", "uint", "0"),
    ("xfce4-power-manager", "/xfce4-power-manager/lock-screen-suspend-hibernate", "bool", "false"),
    ("xfce4-screensaver", "/saver/enabled", "bool", "false"),
    ("xfce4-screensaver", "/lock/enabled", "bool", "false"),
    ("xfce4-screensaver", "/lock/saver-activation/enabled", "bool", "false"),
    ("xfce4-screensaver", "/lock/sleep-activation", "bool", "false"),
    ("xfce4-session", "/shutdown/LockScreen", "bool", "false"),
)

DEFAULT_XFCONF_RESTORE: tuple[tuple[str, str, str, str], ...] = (
    ("xfce4-power-manager", "/xfce4-power-manager/dpms-enabled", "bool", "true"),
    ("xfce4-power-manager", "/xfce4-power-manager/blank-on-ac", "int", "10"),
    ("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-sleep", "uint", "10"),
    ("xfce4-power-manager", "/xfce4-power-manager/dpms-on-ac-off", "uint", "15"),
    ("xfce4-power-manager", "/xfce4-power-manager/blank-on-battery", "int", "5"),
    ("xfce4-power-manager", "/xfce4-power-manager/dpms-on-battery-sleep", "uint", "5"),
    ("xfce4-power-manager", "/xfce4-power-manager/dpms-on-battery-off", "uint", "10"),
    ("xfce4-power-manager", "/xfce4-power-manager/lock-screen-suspend-hibernate", "bool", "true"),
    ("xfce4-screensaver", "/saver/enabled", "bool", "true"),
    ("xfce4-screensaver", "/lock/enabled", "bool", "true"),
    ("xfce4-screensaver", "/lock/saver-activation/enabled", "bool", "true"),
    ("xfce4-screensaver", "/lock/sleep-activation", "bool", "true"),
    ("xfce4-session", "/shutdown/LockScreen", "bool", "true"),
)

LIGHT_LOCKER_SCHEMA = "apps.light-locker"
LIGHT_LOCKER_TARGETS: tuple[tuple[str, str], ...] = (
    ("lock-after-screensaver", "0"),
    ("late-locking", "false"),
    ("lock-on-suspend", "false"),
    ("lock-on-lid", "false"),
)
DEFAULT_LIGHT_LOCKER_RESTORE: dict[str, str] = {
    "lock-after-screensaver": "5",
    "lock-on-suspend": "true",
}

_ALLOWED_XFCONF_SPECS: dict[tuple[str, str], str] = {
    (channel, prop): value_type for channel, prop, value_type, _ in XFCONF_TARGETS
}
_ALLOWED_LIGHT_LOCKER_KEYS: frozenset[str] = frozenset(key for key, _ in LIGHT_LOCKER_TARGETS)
_AC_TIMEOUT_PROPS: tuple[str, ...] = (
    "/xfce4-power-manager/blank-on-ac",
    "/xfce4-power-manager/dpms-on-ac-sleep",
    "/xfce4-power-manager/dpms-on-ac-off",
    "/xfce4-power-manager/inactivity-on-ac",
)
_GVARIANT_LOCKER_VALUE_RE = re.compile(r"^(?:true|false|(?:uint32\s+)?[0-9]{1,5})$")
_MAX_TIMEOUT_MINUTES = 1440

_power_lock = threading.Lock()


class PowerSavingUnsupportedError(LinuxControlError):
    """Raised when desktop power-saving management is requested outside XFCE X11."""


@dataclass(frozen=True, slots=True)
class PowerSavingStatus:
    supported: bool
    enabled: bool | None
    has_backup: bool
    active_lockers: list[str]


def _config_base() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    return Path(xdg) if xdg else Path.home() / ".config"


def _backup_path() -> Path:
    return _config_base() / BACKUP_FILENAME


def _autostart_dir() -> Path:
    return _config_base() / "autostart"


def _session_env() -> dict[str, str]:
    env = os.environ.copy()
    if not env.get("DBUS_SESSION_BUS_ADDRESS"):
        bus_path = f"/run/user/{os.getuid()}/bus"
        try:
            if stat.S_ISSOCK(os.stat(bus_path).st_mode):
                env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={bus_path}"
        except OSError:
            pass
    return env


def _run_tool(args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str] | None:
    """Execute a desktop preference CLI strictly with shell=False and bounded timeout."""
    try:
        return subprocess.run(
            args,
            check=False,
            shell=False,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
            env=env,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        logger.debug("Power-saving helper %s failed: %s", args[0], exc)
        return None


def _detect_capabilities(env: dict[str, str]) -> tuple[bool, bool, set[str]]:
    if detect_session_type() != "x11":
        return False, False, set()

    has_xfconf = shutil.which("xfconf-query") is not None
    locker_keys: set[str] = set()
    if shutil.which("gsettings") is not None:
        schemas = _run_tool(["gsettings", "list-schemas"], env)
        if schemas is not None and schemas.returncode == 0:
            if LIGHT_LOCKER_SCHEMA in schemas.stdout.splitlines():
                keys_res = _run_tool(["gsettings", "list-keys", LIGHT_LOCKER_SCHEMA], env)
                if keys_res is not None and keys_res.returncode == 0:
                    locker_keys = set(keys_res.stdout.splitlines())

    supported = has_xfconf or bool(locker_keys)
    return supported, has_xfconf, locker_keys


def _is_managed_override_present(filename: str) -> bool:
    path = _autostart_dir() / filename
    try:
        return path.is_file() and TV_MODE_MARKER in path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False


def _write_hidden_autostart_override(filename: str, entry_name: str) -> None:
    if not (SYSTEM_AUTOSTART_DIR / filename).is_file():
        return
    target_dir = _autostart_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target_file = target_dir / filename
    tmp_path: str | None = None
    try:
        fd, tmp_path = tempfile.mkstemp(dir=target_dir, prefix=f".{filename}.", suffix=".tmp")
        content = (
            f"{TV_MODE_MARKER}\n"
            "[Desktop Entry]\n"
            "Type=Application\n"
            f"Name={entry_name}\n"
            "Hidden=true\n"
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, target_file)
    except OSError as exc:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        logger.error("Failed writing autostart override %s: %s", target_file, exc)
        raise CommandExecutionError("autostart") from exc


def _remove_managed_autostart_override(filename: str) -> None:
    if not _is_managed_override_present(filename):
        return
    try:
        (_autostart_dir() / filename).unlink(missing_ok=True)
    except OSError as exc:
        logger.error("Failed removing autostart override %s: %s", filename, exc)
        raise CommandExecutionError("autostart") from exc


def _parse_non_negative_int(raw: str) -> int | None:
    cleaned = raw.strip()
    if cleaned.startswith("uint32 "):
        cleaned = cleaned[len("uint32 ") :].strip()
    return int(cleaned) if cleaned.isdigit() else None


def _is_valid_xfconf_value(value_type: str, value: str) -> bool:
    if value_type == "bool":
        return value in ("true", "false")
    if value_type in ("int", "uint"):
        return value.isdigit() and 0 <= int(value) <= _MAX_TIMEOUT_MINUTES
    return False


def _save_backup_if_absent(has_xfconf: bool, locker_keys: set[str], env: dict[str, str]) -> None:
    backup = _backup_path()
    if backup.exists():
        return

    xfconf_entries: list[dict[str, object]] = []
    if has_xfconf:
        for channel, prop, value_type, _ in XFCONF_TARGETS:
            res = _run_tool(["xfconf-query", "-c", channel, "-p", prop], env)
            if res is not None and res.returncode == 0:
                xfconf_entries.append(
                    {
                        "channel": channel,
                        "property": prop,
                        "type": value_type,
                        "exists": True,
                        "value": res.stdout.strip(),
                    }
                )
            else:
                xfconf_entries.append(
                    {
                        "channel": channel,
                        "property": prop,
                        "type": value_type,
                        "exists": False,
                    }
                )

    locker_entries: dict[str, str] = {}
    for key, _ in LIGHT_LOCKER_TARGETS:
        if key in locker_keys:
            res = _run_tool(["gsettings", "get", LIGHT_LOCKER_SCHEMA, key], env)
            if res is not None and res.returncode == 0:
                locker_entries[key] = res.stdout.strip()

    snapshot = {"xfconf": xfconf_entries, "light_locker": locker_entries}
    tmp_path: str | None = None
    try:
        backup.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            dir=backup.parent,
            prefix=f".{BACKUP_FILENAME}.",
            suffix=".tmp",
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(snapshot, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, backup)
    except OSError as exc:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        logger.error("Failed saving power-saving backup to %s: %s", backup, exc)
        raise CommandExecutionError("power-saving-backup") from exc


def _read_active_lockers(has_xfconf: bool, env: dict[str, str]) -> list[str]:
    active: list[str] = []
    ll_res = _run_tool(["pgrep", "-x", "light-locker"], env)
    if ll_res is not None and ll_res.returncode == 0:
        active.append("light-locker")

    xs_res = _run_tool(["pgrep", "-x", "xfce4-screensaver"], env)
    if xs_res is not None and xs_res.returncode == 0:
        lock_state = ""
        if has_xfconf:
            prop_res = _run_tool(["xfconf-query", "-c", "xfce4-screensaver", "-p", "/lock/enabled"], env)
            if prop_res is not None and prop_res.returncode == 0:
                lock_state = prop_res.stdout.strip().lower()
        if lock_state != "false":
            active.append("xfce4-screensaver")
    return active


def _read_status_unlocked(
    supported: bool,
    has_xfconf: bool,
    locker_keys: set[str],
    env: dict[str, str],
) -> PowerSavingStatus:
    has_backup = _backup_path().is_file()
    if not supported:
        return PowerSavingStatus(supported=False, enabled=None, has_backup=has_backup, active_lockers=[])

    active_lockers = _read_active_lockers(has_xfconf, env)
    is_enabled = bool(active_lockers)

    if has_xfconf and not is_enabled:
        for prop in _AC_TIMEOUT_PROPS:
            res = _run_tool(["xfconf-query", "-c", "xfce4-power-manager", "-p", prop], env)
            if res is not None and res.returncode == 0:
                minutes = _parse_non_negative_int(res.stdout)
                if minutes is not None and minutes > 0:
                    is_enabled = True
                    break

    if has_xfconf and not is_enabled and not _is_managed_override_present("xfce4-screensaver.desktop"):
        for prop in ("/saver/enabled", "/lock/enabled"):
            res = _run_tool(["xfconf-query", "-c", "xfce4-screensaver", "-p", prop], env)
            if res is not None and res.returncode == 0 and res.stdout.strip().lower() == "true":
                is_enabled = True
                break

    if (
        not is_enabled
        and "lock-after-screensaver" in locker_keys
        and not _is_managed_override_present("light-locker.desktop")
    ):
        res = _run_tool(["gsettings", "get", LIGHT_LOCKER_SCHEMA, "lock-after-screensaver"], env)
        if res is not None and res.returncode == 0:
            seconds = _parse_non_negative_int(res.stdout)
            if seconds is not None and seconds > 0:
                is_enabled = True

    return PowerSavingStatus(
        supported=True,
        enabled=is_enabled,
        has_backup=has_backup,
        active_lockers=active_lockers,
    )


def get_power_saving_status() -> PowerSavingStatus:
    """Inspect whether XFCE X11 idle blanking and screen locking are currently active."""
    with _power_lock:
        env = _session_env()
        supported, has_xfconf, locker_keys = _detect_capabilities(env)
        return _read_status_unlocked(supported, has_xfconf, locker_keys, env)


def _apply_xset_timeouts(sleep_minutes: int, off_minutes: int, *, saver_on: bool, env: dict[str, str]) -> None:
    if not env.get("DISPLAY") or shutil.which("xset") is None:
        return
    sleep_sec = max(0, sleep_minutes) * 60
    off_sec = max(0, off_minutes) * 60
    _run_tool(["xset", "s", "on" if saver_on else "off"], env)
    _run_tool(["xset", "dpms", str(sleep_sec), str(sleep_sec), str(off_sec)], env)


def _disable_power_saving(has_xfconf: bool, locker_keys: set[str], env: dict[str, str]) -> None:
    _save_backup_if_absent(has_xfconf, locker_keys, env)

    failures = 0
    if has_xfconf:
        for channel, prop, value_type, value in XFCONF_TARGETS:
            res = _run_tool(
                ["xfconf-query", "-c", channel, "-p", prop, "-n", "-t", value_type, "-s", value],
                env,
            )
            if res is None or res.returncode != 0:
                failures += 1

    for key, value in LIGHT_LOCKER_TARGETS:
        if key in locker_keys:
            res = _run_tool(["gsettings", "set", LIGHT_LOCKER_SCHEMA, key, value], env)
            if res is None or res.returncode != 0:
                failures += 1

    if failures > 0:
        logger.error("Failed applying %s desktop preference write(s) while disabling power saving", failures)
        raise CommandExecutionError("power-saving")

    for filename, label in LOCKER_AUTOSTART_ENTRIES:
        _write_hidden_autostart_override(filename, label)

    _run_tool(["pkill", "-x", "light-locker"], env)
    _run_tool(["pkill", "-x", "xfce4-screensaver"], env)
    _apply_xset_timeouts(0, 0, saver_on=False, env=env)


def _snapshot_has_power_saving(snapshot: dict[str, object]) -> bool:
    """Return True if a saved snapshot keeps at least one idle timeout or lock enabled."""
    raw_xfconf = snapshot.get("xfconf")
    if isinstance(raw_xfconf, list):
        for item in raw_xfconf:
            if not isinstance(item, dict) or item.get("exists") is not True:
                continue
            prop = item.get("property")
            value = str(item.get("value", "")).strip().lower()
            if prop in _AC_TIMEOUT_PROPS:
                minutes = _parse_non_negative_int(value)
                if minutes is not None and minutes > 0:
                    return True
            elif prop in ("/saver/enabled", "/lock/enabled") and value == "true":
                return True

    raw_locker = snapshot.get("light_locker")
    if isinstance(raw_locker, dict):
        raw_delay = raw_locker.get("lock-after-screensaver")
        if raw_delay is not None:
            seconds = _parse_non_negative_int(str(raw_delay))
            if seconds is not None and seconds > 0:
                return True
    return False


def _restore_power_saving(has_xfconf: bool, locker_keys: set[str], env: dict[str, str]) -> None:
    backup = _backup_path()
    snapshot: dict[str, object] | None = None
    if backup.is_file():
        try:
            loaded = json.loads(backup.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and _snapshot_has_power_saving(loaded):
                snapshot = loaded
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Power-saving backup %s unreadable; applying XFCE defaults: %s", backup, exc)

    failures = 0
    sleep_minutes = 10
    off_minutes = 15

    if snapshot is not None:
        raw_xfconf = snapshot.get("xfconf")
        if has_xfconf and isinstance(raw_xfconf, list):
            for item in raw_xfconf:
                if not isinstance(item, dict):
                    continue
                channel = item.get("channel")
                prop = item.get("property")
                if not isinstance(channel, str) or not isinstance(prop, str):
                    continue
                expected_type = _ALLOWED_XFCONF_SPECS.get((channel, prop))
                if expected_type is None:
                    continue
                if item.get("exists") is True:
                    value = str(item.get("value", "")).strip()
                    if not _is_valid_xfconf_value(expected_type, value):
                        continue
                    res = _run_tool(
                        ["xfconf-query", "-c", channel, "-p", prop, "-n", "-t", expected_type, "-s", value],
                        env,
                    )
                    if res is None or res.returncode != 0:
                        failures += 1
                    elif prop == "/xfce4-power-manager/dpms-on-ac-sleep":
                        sleep_minutes = int(value)
                    elif prop == "/xfce4-power-manager/dpms-on-ac-off":
                        off_minutes = int(value)
                else:
                    _run_tool(["xfconf-query", "-c", channel, "-p", prop, "-r"], env)

        raw_locker = snapshot.get("light_locker")
        if isinstance(raw_locker, dict):
            for key, raw_value in raw_locker.items():
                if key not in _ALLOWED_LIGHT_LOCKER_KEYS or key not in locker_keys:
                    continue
                value = str(raw_value).strip()
                if not _GVARIANT_LOCKER_VALUE_RE.match(value):
                    continue
                res = _run_tool(["gsettings", "set", LIGHT_LOCKER_SCHEMA, key, value], env)
                if res is None or res.returncode != 0:
                    failures += 1

        if failures > 0:
            logger.error("Failed restoring %s power-saving preference(s); keeping backup", failures)
            raise CommandExecutionError("power-saving")
        backup.unlink(missing_ok=True)
    else:
        if has_xfconf:
            for channel, prop, value_type, value in DEFAULT_XFCONF_RESTORE:
                res = _run_tool(
                    ["xfconf-query", "-c", channel, "-p", prop, "-n", "-t", value_type, "-s", value],
                    env,
                )
                if res is None or res.returncode != 0:
                    failures += 1
        for key, value in DEFAULT_LIGHT_LOCKER_RESTORE.items():
            if key in locker_keys:
                res = _run_tool(["gsettings", "set", LIGHT_LOCKER_SCHEMA, key, value], env)
                if res is None or res.returncode != 0:
                    failures += 1
        if failures > 0:
            logger.error("Failed applying %s default power-saving preference(s)", failures)
            raise CommandExecutionError("power-saving")
        backup.unlink(missing_ok=True)

    for filename, _ in LOCKER_AUTOSTART_ENTRIES:
        _remove_managed_autostart_override(filename)

    _apply_xset_timeouts(sleep_minutes, off_minutes, saver_on=True, env=env)


def set_power_saving(enabled: bool) -> PowerSavingStatus:
    """Enable (restore) or disable (TV mode) XFCE X11 idle blanking and screen locking."""
    with _power_lock:
        env = _session_env()
        supported, has_xfconf, locker_keys = _detect_capabilities(env)
        if not supported:
            raise PowerSavingUnsupportedError("XFCE X11 session required")

        if enabled:
            _restore_power_saving(has_xfconf, locker_keys, env)
        else:
            _disable_power_saving(has_xfconf, locker_keys, env)

        return _read_status_unlocked(supported, has_xfconf, locker_keys, env)
