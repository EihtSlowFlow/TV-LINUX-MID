import json
import logging
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlparse

from pydantic import ValidationError

from app.schemas import (
    ALLOWED_INPUT_KEYS,
    ALLOWED_MOUSE_BUTTONS,
    ALLOWED_VOLUME_DELTAS,
    MAX_POINTER_DELTA,
    MAX_SCROLL_TICKS,
    MAX_TYPE_TEXT_LENGTH,
    AppEntry,
    AppsConfig,
    AudioOutput,
    AudioOutputKind,
    PerformanceMode,
    validate_browser_bin,
    validate_http_url,
    validate_input_text,
    validate_search_url_template,
)
from app.services.memory_profile import PerformanceProfile, resolve_performance_profile

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "apps.json"
COMMAND_TIMEOUT_SECONDS = 5
DEFAULT_AUDIO_SINK = "@DEFAULT_SINK@"
MAX_FOCUS_PID_PROBES = 10

SessionType = Literal["wayland", "x11", "unknown"]
InputBackend = Literal["ydotool", "xdotool"]
LaunchOutcome = Literal["launched", "focused", "already_running"]

_XDOTOOL_KEY_MAP: dict[str, str] = {
    "up": "Up",
    "down": "Down",
    "left": "Left",
    "right": "Right",
    "enter": "Return",
    "escape": "Escape",
    "backspace": "BackSpace",
    "tab": "Tab",
    "space": "space",
    "fullscreen": "f",
    "back": "Alt_L+Left",
    "seek_back": "j",
    "seek_forward": "l",
}

# Raw Linux evdev keycodes (linux/input-event-codes.h) required by ydotool 1.0+
_YDOTOOL_KEY_MAP: dict[str, tuple[str, ...]] = {
    "up": ("103:1", "103:0"),
    "down": ("108:1", "108:0"),
    "left": ("105:1", "105:0"),
    "right": ("106:1", "106:0"),
    "enter": ("28:1", "28:0"),
    "escape": ("1:1", "1:0"),
    "backspace": ("14:1", "14:0"),
    "tab": ("15:1", "15:0"),
    "space": ("57:1", "57:0"),
    "fullscreen": ("33:1", "33:0"),
    "back": ("56:1", "105:1", "105:0", "56:0"),
    "seek_back": ("36:1", "36:0"),
    "seek_forward": ("38:1", "38:0"),
}

_XDOTOOL_CLICK_MAP: dict[str, list[str]] = {
    "left": ["xdotool", "click", "1"],
    "right": ["xdotool", "click", "3"],
    "middle": ["xdotool", "click", "2"],
    "double": ["xdotool", "click", "--repeat", "2", "--delay", "80", "1"],
}

# ydotool 1.0+ click bitmasks: 0x40 (down) | 0x80 (up) = 0xC0 + button index
_YDOTOOL_CLICK_MAP: dict[str, list[str]] = {
    "left": ["ydotool", "click", "0xC0"],
    "right": ["ydotool", "click", "0xC1"],
    "middle": ["ydotool", "click", "0xC2"],
    "double": ["ydotool", "click", "--repeat", "2", "--next-delay", "80", "0xC0"],
}

_state_lock = threading.Lock()
_config_write_lock = threading.Lock()
_active_app_id: str | None = None
_open_app_order: list[str] = []
_full_browser_open = False
_screen_asleep = False


class LinuxControlError(RuntimeError):
    """Base error raised by Linux OS integration wrappers."""


class ConfigError(LinuxControlError):
    """Raised when apps.json is missing, unreadable, or invalid."""


class CommandNotFoundError(LinuxControlError):
    """Raised when a required external binary is not installed."""


class CommandExecutionError(LinuxControlError):
    """Raised when an external command exits with an error or times out."""


def reset_runtime_state() -> None:
    """Reset in-memory browser tracking and display standby flags (used in tests)."""
    global _active_app_id, _full_browser_open, _screen_asleep
    with _state_lock:
        _active_app_id = None
        _open_app_order.clear()
        _full_browser_open = False
        _screen_asleep = False


def can_use_persistent_windows(profile: PerformanceProfile) -> bool:
    """Return True when multi-window X11 caching with xdotool is supported and enabled."""
    return (
        profile.max_open_apps > 1
        and detect_session_type() == "x11"
        and shutil.which("xdotool") is not None
    )


def is_screen_asleep() -> bool:
    with _state_lock:
        return _screen_asleep


def detect_session_type() -> SessionType:
    """Detect active desktop session type from inherited user session environment."""
    session_hint = os.environ.get("XDG_SESSION_TYPE", "").strip().lower()
    if os.environ.get("WAYLAND_DISPLAY") or session_hint == "wayland":
        return "wayland"
    if os.environ.get("DISPLAY") or session_hint == "x11":
        return "x11"
    return "unknown"


def resolve_profile_dir(profile_dir: str) -> str:
    """Expand and guard the dedicated browser profile directory used with pkill/pgrep -f."""
    if not profile_dir or not profile_dir.strip() or any(ord(ch) < 32 for ch in profile_dir):
        raise ConfigError("profile_dir must be a non-empty path without control characters")

    expanded = os.path.normpath(os.path.expanduser(profile_dir))
    if not os.path.isabs(expanded):
        raise ConfigError("profile_dir must resolve to an absolute path")

    resolved_path = Path(expanded)
    home_path = Path(os.path.normpath(os.path.expanduser("~")))

    # Prevent pkill -f from matching broad system prefixes or the user's entire home directory
    if len(resolved_path.parts) < 3 or resolved_path == home_path or resolved_path in home_path.parents:
        raise ConfigError("profile_dir must point to a dedicated subdirectory")

    return expanded


def load_apps_config(config_path: Path | None = None) -> AppsConfig:
    """Load and validate browser settings and allowed streaming platforms from JSON."""
    target_path = config_path or DEFAULT_CONFIG_PATH
    try:
        raw_content = target_path.read_text(encoding="utf-8")
        data = json.loads(raw_content)
        config = AppsConfig.model_validate(data)
        resolve_profile_dir(config.profile_dir)
    except (OSError, json.JSONDecodeError, ValidationError, ConfigError) as exc:
        logger.error("Failed to load apps configuration from %s: %s", target_path, exc)
        raise ConfigError("Invalid apps configuration") from exc
    return config


def get_app_by_id(app_id: str, config_path: Path | None = None) -> AppEntry | None:
    """Return the allowlisted AppEntry matching app_id, or None if absent."""
    config = load_apps_config(config_path)
    return next((entry for entry in config.apps if entry.id == app_id), None)


_PACTL_PROFILE_RE = re.compile(
    r"^\t\t([^:\s]+(?::[^:\s]+)*):\s*(.+?)\s*\(sinks:\s*(\d+),\s*sources:\s*\d+,\s*priority:\s*(\d+)(?:,\s*available:\s*(\w+))?\)\s*$"
)
_AUDIO_KIND_ORDER: dict[AudioOutputKind, int] = {
    "hdmi": 0,
    "speaker": 1,
    "headphones": 2,
    "bluetooth": 3,
}


class AudioOutputNotFoundError(LinuxControlError):
    """Raised when a requested audio output id is not in the live pactl allowlist."""


def _run_command(
    args: list[str],
    *,
    check: bool = True,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute a system binary with shell=False and log failures server-side only."""
    binary = args[0]
    run_kwargs: dict[str, object] = {
        "check": check,
        "shell": False,
        "capture_output": True,
        "text": True,
        "timeout": COMMAND_TIMEOUT_SECONDS,
    }
    if env is not None:
        run_kwargs["env"] = env
        run_kwargs["encoding"] = "utf-8"
        run_kwargs["errors"] = "replace"
    try:
        return subprocess.run(args, **run_kwargs)  # type: ignore[call-overload]
    except FileNotFoundError as exc:
        logger.error("System binary not found: %s", binary)
        raise CommandNotFoundError(binary) from exc
    except subprocess.CalledProcessError as exc:
        logger.error(
            "Command %s failed with exit code %s: %s",
            binary,
            exc.returncode,
            (exc.stderr or "").strip(),
        )
        raise CommandExecutionError(binary) from exc
    except subprocess.TimeoutExpired as exc:
        logger.error("Command %s timed out after %ss", binary, COMMAND_TIMEOUT_SECONDS)
        raise CommandExecutionError(binary) from exc
    except OSError as exc:
        logger.error("OS error executing %s: %s", binary, exc)
        raise CommandExecutionError(binary) from exc


def _c_locale_env() -> dict[str, str]:
    """Force English pactl headings while keeping inherited desktop session variables."""
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    return env


def _run_best_effort(args: list[str]) -> subprocess.CompletedProcess[str] | None:
    """Run an optional helper command without failing the parent action on error."""
    try:
        return subprocess.run(
            args,
            check=False,
            shell=False,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        logger.debug("Optional command %s skipped: %s", args[0], exc)
        return None


def get_profile_pids(profile_dir: str) -> list[str] | None:
    """Return PIDs for the dedicated TV browser profile, or None if pgrep is unavailable."""
    resolved_profile = resolve_profile_dir(profile_dir)
    result = _run_best_effort(["pgrep", "-f", resolved_profile])
    if result is None:
        return None
    if result.returncode == 1:
        return []
    if result.returncode != 0:
        logger.warning(
            "pgrep exited with unexpected code %s: %s",
            result.returncode,
            (result.stderr or "").strip(),
        )
        return None

    own_pid = str(os.getpid())
    return [
        token
        for line in result.stdout.splitlines()
        if (token := line.strip()).isdigit() and token != own_pid
    ]


def get_browser_app_state(profile_dir: str) -> tuple[str | None, list[str]]:
    """Return (active_app_id, open_app_ids) after checking that the TV profile is still alive."""
    global _active_app_id, _full_browser_open
    with _state_lock:
        current = _active_app_id
        open_snapshot = list(_open_app_order)
    if current is None and not open_snapshot:
        return None, []

    pids = get_profile_pids(profile_dir)
    if pids is None:
        return current, open_snapshot
    if not pids:
        with _state_lock:
            if _active_app_id == current:
                _active_app_id = None
            if _open_app_order == open_snapshot:
                _open_app_order.clear()
                _full_browser_open = False
        return None, []
    return current, open_snapshot


def get_active_app_id(profile_dir: str) -> str | None:
    """Return active app_id if its dedicated browser profile is still alive."""
    active_id, _ = get_browser_app_state(profile_dir)
    return active_id


def get_open_app_ids(profile_dir: str) -> list[str]:
    """Return tracked open platform ids (oldest to most recently used) if TV browser is alive."""
    _, open_ids = get_browser_app_state(profile_dir)
    return open_ids


def _app_hostname(url: str) -> str:
    return (urlparse(url).hostname or "").strip().lower()


def _find_app_window_ids(url: str, profile_pids: list[str]) -> list[str]:
    """Find visible X11 window ids for url's host owned strictly by the dedicated TV profile."""
    hostname = _app_hostname(url)
    if not hostname or not profile_pids:
        return []
    pattern = f"^{re.escape(hostname)}(_|$)"
    search = _run_best_effort(["xdotool", "search", "--onlyvisible", "--classname", pattern])
    if search is None or search.returncode != 0:
        return []

    allowed_pids = set(profile_pids)
    matched: list[str] = []
    for line in search.stdout.splitlines():
        window_id = line.strip()
        if not window_id.isdigit():
            continue
        pid_res = _run_best_effort(["xdotool", "getwindowpid", window_id])
        if pid_res is None:
            return []
        if pid_res.returncode == 0 and pid_res.stdout.strip() in allowed_pids:
            matched.append(window_id)
    return matched


def _close_app_windows(url: str, profile_pids: list[str]) -> None:
    """Ask X11 gracefully to close only the dedicated-profile windows matching url."""
    for window_id in _find_app_window_ids(url, profile_pids):
        _run_best_effort(["xdotool", "windowclose", window_id])


def _evict_excess_apps(
    config: AppsConfig,
    keep_app_id: str | None,
    max_open_apps: int,
    profile_pids: list[str],
) -> None:
    """Drop least-recently-used tracked apps beyond max_open_apps and close their windows."""
    max_others = max(0, max_open_apps - (1 if keep_app_id is not None else 0))
    evicted_ids: list[str] = []
    with _state_lock:
        others = [app_id for app_id in _open_app_order if app_id != keep_app_id]
        overflow = len(others) - max_others
        if overflow > 0:
            evicted_ids = others[:overflow]
            evicted_set = set(evicted_ids)
            _open_app_order[:] = [app_id for app_id in _open_app_order if app_id not in evicted_set]

    if not evicted_ids or not profile_pids:
        return
    entries_by_id = {entry.id: entry for entry in config.apps}
    for app_id in evicted_ids:
        entry = entries_by_id.get(app_id)
        if entry is not None:
            _close_app_windows(entry.url, profile_pids)


def _record_app_open(app_id: str) -> None:
    global _active_app_id, _full_browser_open
    with _state_lock:
        _open_app_order[:] = [existing for existing in _open_app_order if existing != app_id]
        _open_app_order.append(app_id)
        _active_app_id = app_id
        _full_browser_open = False


def _remove_tracked_app(app_id: str) -> None:
    global _active_app_id
    with _state_lock:
        _open_app_order[:] = [existing for existing in _open_app_order if existing != app_id]
        if _active_app_id == app_id:
            _active_app_id = None


def _clear_tracked_apps() -> None:
    global _active_app_id, _full_browser_open
    with _state_lock:
        _active_app_id = None
        _open_app_order.clear()
        _full_browser_open = False


def _validate_app_launch(browser_bin: str, profile_dir: str, url: str) -> tuple[str, str, str]:
    try:
        validated_browser = validate_browser_bin(browser_bin)
        validated_url = validate_http_url(url)
    except ValueError as exc:
        logger.error("Invalid browser launch arguments: %s", exc)
        raise ConfigError("Invalid browser launch configuration") from exc
    resolved_profile = resolve_profile_dir(profile_dir)
    return validated_browser, resolved_profile, validated_url


def _spawn_browser_app(validated_browser: str, resolved_profile: str, validated_url: str) -> None:
    try:
        subprocess.Popen(
            [
                validated_browser,
                f"--user-data-dir={resolved_profile}",
                f"--app={validated_url}",
                "--start-fullscreen",
            ],
            shell=False,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError as exc:
        logger.error("Browser binary not found: %s", validated_browser)
        raise CommandNotFoundError(validated_browser) from exc
    except OSError as exc:
        logger.error("Failed to launch browser %s: %s", validated_browser, exc)
        raise CommandExecutionError(validated_browser) from exc


def get_performance_status(
    config_path: Path | None = None,
) -> tuple[PerformanceProfile, bool, list[str]]:
    """Return resolved RAM performance profile, persistent-window capability, and open apps."""
    config = load_apps_config(config_path)
    profile = resolve_performance_profile(config.performance_preset, config.max_open_apps)
    persistent = can_use_persistent_windows(profile)
    valid_ids = {entry.id for entry in config.apps}
    open_ids = [app_id for app_id in get_open_app_ids(config.profile_dir) if app_id in valid_ids]
    return profile, persistent, open_ids


def update_performance_preset(
    mode: PerformanceMode,
    config_path: Path | None = None,
) -> tuple[PerformanceProfile, bool, list[str]]:
    """Atomically save performance_preset to apps.json and evict excess warm app windows."""
    target_path = config_path or DEFAULT_CONFIG_PATH
    with _config_write_lock:
        tmp_path: str | None = None
        try:
            raw_content = target_path.read_text(encoding="utf-8")
            data = json.loads(raw_content)
            if not isinstance(data, dict):
                raise ConfigError("apps.json root must be a JSON object")
            updated = dict(data)
            updated["performance_preset"] = mode
            # Clear explicit override so selecting a preset always applies predictably
            updated.pop("max_open_apps", None)
            config = AppsConfig.model_validate(updated)
            resolve_profile_dir(config.profile_dir)

            existing_mode = stat.S_IMODE(target_path.stat().st_mode)
            serialized = json.dumps(updated, indent=2, ensure_ascii=False) + "\n"
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=target_path.parent,
                prefix=f".{target_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                tmp_path = handle.name
                handle.write(serialized)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp_path, existing_mode)
            os.replace(tmp_path, target_path)
        except (OSError, json.JSONDecodeError, ValidationError, ConfigError) as exc:
            if tmp_path is not None:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            logger.error("Failed to save performance preset to %s: %s", target_path, exc)
            raise ConfigError("Invalid apps configuration") from exc

    profile = resolve_performance_profile(config.performance_preset, config.max_open_apps)
    persistent = can_use_persistent_windows(profile)
    current_active, open_order = get_browser_app_state(config.profile_dir)
    if len(open_order) > profile.max_open_apps:
        keep_id = current_active if current_active in open_order else open_order[-1]
        can_close_x11 = detect_session_type() == "x11" and shutil.which("xdotool") is not None
        pids = (get_profile_pids(config.profile_dir) or []) if can_close_x11 else []
        _evict_excess_apps(config, keep_id, profile.max_open_apps, pids)

    valid_ids = {entry.id for entry in config.apps}
    with _state_lock:
        remaining = [app_id for app_id in _open_app_order if app_id in valid_ids]
    return profile, persistent, remaining


def _focus_pid_with_xdotool(pid: str) -> bool | None:
    search = _run_best_effort(["xdotool", "search", "--onlyvisible", "--pid", pid])
    if search is None:
        return None
    if search.returncode != 0:
        return False
    window_ids = [token for line in search.stdout.splitlines() if (token := line.strip()).isdigit()]
    for window_id in window_ids:
        activate = _run_best_effort(["xdotool", "windowactivate", window_id])
        if activate is None:
            return None
        if activate.returncode == 0:
            return True
    return False


def _focus_pid_with_kdotool(pid: str) -> bool | None:
    activate = _run_best_effort(["kdotool", "search", "--pid", pid, "windowactivate"])
    if activate is None:
        return None
    return activate.returncode == 0


def _try_focus_pids(pids: list[str], helper: Callable[[str], bool | None]) -> bool:
    for pid in pids:
        result = helper(pid)
        if result is True:
            return True
        if result is None:
            # Stop probing remaining PIDs when the window helper binary is unavailable
            return False
    return False


def focus_platform(profile_dir: str, pids: list[str] | None = None) -> bool:
    """Best-effort attempt to raise the existing TV browser window to the front."""
    target_pids = pids if pids is not None else get_profile_pids(profile_dir)
    if not target_pids:
        return False

    session = detect_session_type()
    candidates = target_pids[:MAX_FOCUS_PID_PROBES]

    if session == "wayland":
        if _try_focus_pids(candidates, _focus_pid_with_kdotool):
            return True
        # Chrome frequently runs under XWayland when DISPLAY is exported
        if os.environ.get("DISPLAY"):
            return _try_focus_pids(candidates, _focus_pid_with_xdotool)
        return False

    if session == "x11":
        return _try_focus_pids(candidates, _focus_pid_with_xdotool)
    return False


def _close_profile_processes(resolved_profile: str, *, required: bool = True) -> None:
    # pkill returns 1 when no previous TV browser instance is running
    if required:
        pkill_result = _run_command(["pkill", "-f", resolved_profile], check=False)
    else:
        pkill_result = _run_best_effort(["pkill", "-f", resolved_profile])
        if pkill_result is None:
            return

    if pkill_result.returncode not in (0, 1):
        logger.warning(
            "pkill exited with unexpected code %s: %s",
            pkill_result.returncode,
            (pkill_result.stderr or "").strip(),
        )


def open_platform(browser_bin: str, profile_dir: str, url: str) -> None:
    """Close any previous dedicated-profile TV browser instance and open url in fullscreen app mode."""
    validated_browser, resolved_profile, validated_url = _validate_app_launch(
        browser_bin, profile_dir, url
    )
    _close_profile_processes(resolved_profile, required=True)
    _spawn_browser_app(validated_browser, resolved_profile, validated_url)


def activate_platform(
    config: AppsConfig,
    app_entry: AppEntry,
    *,
    force: bool = False,
) -> LaunchOutcome:
    """Focus a warm/active app when possible, evicting LRU windows on X11 or restarting otherwise."""
    global _screen_asleep

    with _state_lock:
        current_active = _active_app_id
        open_snapshot = list(_open_app_order)
        was_full_browser = _full_browser_open
        was_asleep = _screen_asleep

    if was_asleep and _try_wake_display_best_effort():
        with _state_lock:
            _screen_asleep = False

    profile = resolve_performance_profile(config.performance_preset, config.max_open_apps)
    if (
        can_use_persistent_windows(profile)
        and not was_full_browser
        and (current_active is not None or bool(open_snapshot))
    ):
        profile_pids = get_profile_pids(config.profile_dir)
        if profile_pids:
            if not force and current_active == app_entry.id and len(open_snapshot) <= 1:
                return (
                    "focused"
                    if focus_platform(config.profile_dir, pids=profile_pids)
                    else "already_running"
                )
            target_windows = _find_app_window_ids(app_entry.url, profile_pids)
            if not force and target_windows:
                if current_active != app_entry.id:
                    _run_best_effort(["playerctl", "pause"])
                activate = _run_best_effort(["xdotool", "windowactivate", target_windows[0]])
                if activate is not None and activate.returncode == 0:
                    _record_app_open(app_entry.id)
                    return "focused"

            if force and target_windows:
                _close_app_windows(app_entry.url, profile_pids)
                _remove_tracked_app(app_entry.id)
            if current_active != app_entry.id:
                _run_best_effort(["playerctl", "pause"])
            validated_browser, resolved_profile, validated_url = _validate_app_launch(
                config.browser_bin, config.profile_dir, app_entry.url
            )
            _evict_excess_apps(config, app_entry.id, profile.max_open_apps, profile_pids)
            _spawn_browser_app(validated_browser, resolved_profile, validated_url)
            _record_app_open(app_entry.id)
            return "launched"

    if not force and not was_full_browser and current_active == app_entry.id:
        pids = get_profile_pids(config.profile_dir)
        if pids:
            return "focused" if focus_platform(config.profile_dir, pids=pids) else "already_running"

    _clear_tracked_apps()
    open_platform(config.browser_bin, config.profile_dir, app_entry.url)
    _record_app_open(app_entry.id)
    return "launched"


def build_search_url(search_url_template: str, query: str) -> str:
    """Safely encode query into an allowlisted search URL template (works in path or query)."""
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in query):
        raise ValueError("query must not contain control characters")
    cleaned = query.strip()
    if not cleaned or len(cleaned) > MAX_TYPE_TEXT_LENGTH:
        raise ValueError("query must be non-empty and within length bounds")

    validated_template = validate_search_url_template(search_url_template)
    assert validated_template is not None
    # Percent-encode spaces as %20 (and slash/ampersand/hash) for both path and query templates
    encoded_query = quote(cleaned, safe="")
    return validate_http_url(validated_template.replace("{query}", encoded_query, 1))


def search_platform(config: AppsConfig, app_entry: AppEntry, query: str) -> str:
    """Open the allowlisted platform search results page directly in fullscreen app mode."""
    global _screen_asleep

    if app_entry.search_url is None:
        raise ValueError(f"Search is not configured for {app_entry.id}")

    cleaned = query.strip()
    target_url = build_search_url(app_entry.search_url, cleaned)

    with _state_lock:
        current_active = _active_app_id
        open_snapshot = list(_open_app_order)
        was_full_browser = _full_browser_open
        was_asleep = _screen_asleep

    if was_asleep and _try_wake_display_best_effort():
        with _state_lock:
            _screen_asleep = False

    profile = resolve_performance_profile(config.performance_preset, config.max_open_apps)
    if (
        can_use_persistent_windows(profile)
        and not was_full_browser
        and (current_active is not None or bool(open_snapshot))
    ):
        profile_pids = get_profile_pids(config.profile_dir)
        if profile_pids:
            validated_browser, resolved_profile, validated_url = _validate_app_launch(
                config.browser_bin, config.profile_dir, target_url
            )
            _run_best_effort(["playerctl", "pause"])
            _close_app_windows(app_entry.url, profile_pids)
            _remove_tracked_app(app_entry.id)
            _evict_excess_apps(config, app_entry.id, profile.max_open_apps, profile_pids)
            _spawn_browser_app(validated_browser, resolved_profile, validated_url)
            _record_app_open(app_entry.id)
            return cleaned

    _clear_tracked_apps()
    open_platform(config.browser_bin, config.profile_dir, target_url)
    _record_app_open(app_entry.id)
    return cleaned


def open_browser_full(config_path: Path | None = None) -> None:
    """Open the dedicated TV browser profile as a normal window (tabs, menu, login, extensions)."""
    global _full_browser_open, _screen_asleep

    config = load_apps_config(config_path)
    validated_browser = validate_browser_bin(config.browser_bin)
    resolved_profile = resolve_profile_dir(config.profile_dir)

    with _state_lock:
        was_asleep = _screen_asleep
    _clear_tracked_apps()

    if was_asleep and _try_wake_display_best_effort():
        with _state_lock:
            _screen_asleep = False

    _close_profile_processes(resolved_profile, required=True)

    try:
        subprocess.Popen(
            [
                validated_browser,
                f"--user-data-dir={resolved_profile}",
                "--no-first-run",
                "--no-default-browser-check",
                "--start-maximized",
            ],
            shell=False,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError as exc:
        logger.error("Browser binary not found: %s", validated_browser)
        raise CommandNotFoundError(validated_browser) from exc
    except OSError as exc:
        logger.error("Failed to launch browser %s: %s", validated_browser, exc)
        raise CommandExecutionError(validated_browser) from exc
    with _state_lock:
        _full_browser_open = True


def media_play_pause() -> None:
    _run_command(["playerctl", "play-pause"])


def media_next() -> None:
    _run_command(["playerctl", "next"])


def media_previous() -> None:
    _run_command(["playerctl", "previous"])


def adjust_volume(delta: str) -> None:
    if delta not in ALLOWED_VOLUME_DELTAS:
        raise ValueError(f"Unsupported volume delta: {delta}")
    _run_command(["pactl", "set-sink-volume", DEFAULT_AUDIO_SINK, delta])


def toggle_mute() -> None:
    _run_command(["pactl", "set-sink-mute", DEFAULT_AUDIO_SINK, "toggle"])


def _classify_audio_kind(name: str, description: str = "", port: str = "") -> AudioOutputKind:
    haystack = f"{name} {description} {port}".lower()
    if "bluez" in haystack or "bluetooth" in haystack:
        return "bluetooth"
    if "hdmi" in haystack or "displayport" in haystack:
        return "hdmi"
    if "headphone" in haystack or "headset" in haystack or "auricular" in haystack:
        return "headphones"
    return "speaker"


def _parse_pactl_sinks(raw_text: str) -> list[dict[str, str]]:
    sinks: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for line in raw_text.splitlines():
        if line.startswith("Sink #"):
            if current and current.get("name"):
                sinks.append(current)
            current = {}
            continue
        if current is None:
            continue
        if line.startswith("\tName: "):
            current["name"] = line.split(": ", 1)[1].strip()
        elif line.startswith("\tDescription: "):
            current["description"] = line.split(": ", 1)[1].strip()
        elif line.startswith("\tActive Port: "):
            current["active_port"] = line.split(": ", 1)[1].strip()
        elif line.startswith("\t\tdevice.bus_path = "):
            current["bus_path"] = line.split(" = ", 1)[1].strip().strip('"')
    if current and current.get("name"):
        sinks.append(current)
    return sinks


def _parse_pactl_cards(raw_text: str) -> list[dict[str, object]]:
    cards: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    in_profiles = False

    for line in raw_text.splitlines():
        if line.startswith("Card #"):
            if current and current.get("name"):
                cards.append(current)
            current = {"profiles": []}
            in_profiles = False
            continue
        if current is None:
            continue
        if line.startswith("\tName: "):
            current["name"] = line.split(": ", 1)[1].strip()
            in_profiles = False
        elif line.startswith("\tActive Profile: "):
            current["active_profile"] = line.split(": ", 1)[1].strip()
            in_profiles = False
        elif line == "\tProfiles:":
            in_profiles = True
        elif line.startswith("\t") and not line.startswith("\t\t"):
            in_profiles = False
        elif in_profiles:
            match = _PACTL_PROFILE_RE.match(line)
            if match:
                prof_name, prof_desc, sink_count, priority, available = match.groups()
                profiles_list = current["profiles"]
                assert isinstance(profiles_list, list)
                profiles_list.append(
                    {
                        "name": prof_name,
                        "description": prof_desc.strip(),
                        "sinks": int(sink_count),
                        "priority": int(priority),
                        "available": (available or "yes").lower(),
                    }
                )
        elif line.startswith("\t\tdevice.description = "):
            current["description"] = line.split(" = ", 1)[1].strip().strip('"')

    if current and current.get("name"):
        cards.append(current)
    return cards


def _card_device_token(card_name: str) -> str:
    return card_name.removeprefix("alsa_card.").removeprefix("bluez_card.")


def _profile_group(profile_name: str) -> str | None:
    lower = profile_name.lower()
    if lower in {"off", "pro-audio"} or "surround" in lower or "iec958" in lower:
        return None
    if "hdmi" in lower:
        # Distinguish HDMI 1 vs HDMI 2 (extra1) when multiple HDMI outputs are connected
        extra = re.search(r"extra\d+", lower)
        return f"hdmi-{extra.group(0)}" if extra else "hdmi"
    if "analog" in lower:
        return "analog"
    return None


def _friendly_audio_label(name: str, description: str, kind: AudioOutputKind) -> str:
    clean_desc = description.strip()
    if clean_desc and clean_desc != "(null)":
        return clean_desc
    if kind == "hdmi":
        return "HDMI (TV)"
    if kind == "bluetooth":
        return "Bluetooth"
    if kind == "headphones":
        return "Auriculares"
    return name


def list_audio_outputs() -> list[AudioOutput]:
    """Return active PipeWire/PulseAudio sinks plus switchable inactive HDMI/analog card profiles."""
    c_env = _c_locale_env()
    default_res = _run_command(["pactl", "get-default-sink"], check=False, env=c_env)
    default_sink = default_res.stdout.strip() if default_res.returncode == 0 else ""

    sinks_res = _run_command(["pactl", "list", "sinks"], env=c_env)
    raw_sinks = _parse_pactl_sinks(sinks_res.stdout)

    # Hide dummy auto_null sink whenever at least one real output exists
    real_sinks = [s for s in raw_sinks if s["name"] != "auto_null"]
    if real_sinks:
        raw_sinks = real_sinks

    outputs: list[AudioOutput] = []
    for sink in raw_sinks:
        sink_name = sink["name"]
        desc = sink.get("description", "")
        port = sink.get("active_port", "")
        kind = _classify_audio_kind(sink_name, desc, port)
        outputs.append(
            AudioOutput(
                id=f"sink:{sink_name}",
                label=_friendly_audio_label(sink_name, desc, kind),
                kind=kind,
                active=sink_name == default_sink,
            )
        )

    # Also expose available inactive HDMI/analog profiles (single-card Intel HDA notebooks)
    cards_res = _run_command(["pactl", "list", "cards"], check=False, env=c_env)
    if cards_res.returncode == 0:
        for card in _parse_pactl_cards(cards_res.stdout):
            card_name = str(card["name"])
            active_profile = str(card.get("active_profile", ""))
            active_group = _profile_group(active_profile)
            token = _card_device_token(card_name)
            card_sinks = [s for s in raw_sinks if token and token in s["name"]]
            best_by_group: dict[str, dict[str, object]] = {}

            profiles = card.get("profiles", [])
            assert isinstance(profiles, list)
            for prof in profiles:
                if prof["sinks"] < 1 or prof["available"] == "no":
                    continue
                group = _profile_group(str(prof["name"]))
                if group is None or group == active_group:
                    continue
                # Skip if a sink on this same card already covers that group (e.g. active HDMI)
                if group.startswith("hdmi") and any(
                    "hdmi" in s["name"].lower() for s in card_sinks
                ) and group == "hdmi":
                    continue
                if group == "analog" and any("analog" in s["name"].lower() for s in card_sinks):
                    continue
                prev = best_by_group.get(group)
                if prev is None or int(prof["priority"]) > int(prev["priority"]):
                    best_by_group[group] = prof

            card_desc = str(card.get("description", "")).strip()
            for group, prof in best_by_group.items():
                prof_name = str(prof["name"])
                prof_desc = str(prof["description"]).strip()
                kind: AudioOutputKind = "hdmi" if group.startswith("hdmi") else "speaker"
                label = f"{card_desc} — {prof_desc}" if card_desc and prof_desc else (
                    prof_desc or ("HDMI (TV)" if kind == "hdmi" else "Parlantes (Analógico)")
                )
                outputs.append(
                    AudioOutput(
                        id=f"profile:{card_name}::{prof_name}",
                        label=label,
                        kind=kind,
                        active=False,
                    )
                )

    outputs.sort(key=lambda item: (_AUDIO_KIND_ORDER[item.kind], item.label.lower()))
    return outputs


def _move_active_streams_to_sink(sink_name: str) -> None:
    inputs_res = _run_best_effort(["pactl", "list", "short", "sink-inputs"])
    if inputs_res is None or inputs_res.returncode != 0:
        return
    for line in inputs_res.stdout.splitlines():
        parts = line.split()
        if parts and parts[0].isdigit():
            _run_best_effort(["pactl", "move-sink-input", parts[0], sink_name])


def select_audio_output(output_id: str) -> AudioOutput:
    """Switch default audio output strictly against the live pactl allowlist and move streams."""
    outputs = list_audio_outputs()
    selected = next((item for item in outputs if item.id == output_id), None)
    if selected is None:
        raise AudioOutputNotFoundError(output_id)

    if selected.id.startswith("sink:"):
        sink_name = selected.id.removeprefix("sink:")
        _run_command(["pactl", "set-default-sink", sink_name])
        _move_active_streams_to_sink(sink_name)
        return selected.model_copy(update={"active": True})

    if selected.id.startswith("profile:"):
        payload = selected.id.removeprefix("profile:")
        card_name, profile_name = payload.split("::", 1)
        c_env = _c_locale_env()
        before_res = _run_command(["pactl", "list", "short", "sinks"], check=False, env=c_env)
        before_names = {
            line.split()[1] for line in before_res.stdout.splitlines() if len(line.split()) >= 2
        }

        _run_command(["pactl", "set-card-profile", card_name, profile_name])

        after_res = _run_command(["pactl", "list", "short", "sinks"], check=False, env=c_env)
        after_names = [
            line.split()[1] for line in after_res.stdout.splitlines() if len(line.split()) >= 2
        ]
        token = _card_device_token(card_name)
        target_sink = next((name for name in after_names if name not in before_names), None)
        if target_sink is None and token:
            want_hdmi = "hdmi" in profile_name.lower()
            target_sink = next(
                (
                    name
                    for name in after_names
                    if token in name and (("hdmi" in name.lower()) == want_hdmi)
                ),
                None,
            ) or next((name for name in after_names if token in name), None)

        if target_sink:
            _run_command(["pactl", "set-default-sink", target_sink])
            _move_active_streams_to_sink(target_sink)
        return selected.model_copy(update={"active": True})

    raise AudioOutputNotFoundError(output_id)


def set_display_power(state: Literal["off", "on"]) -> None:
    """Turn desktop display output off or on via KDE Wayland DPMS or X11 DPMS."""
    session = detect_session_type()
    if session == "wayland":
        _run_command(["kscreen-doctor", "--dpms", state])
        return
    if session == "x11":
        _run_command(["xset", "dpms", "force", state])
        if state == "on":
            _run_best_effort(["xset", "s", "reset"])
        return

    logger.error("Cannot control display power: neither WAYLAND_DISPLAY nor DISPLAY is set")
    raise CommandExecutionError("display")


def _try_wake_display_best_effort() -> bool:
    try:
        set_display_power("on")
    except LinuxControlError as exc:
        logger.warning("Best-effort display wake skipped: %s", exc)
        return False
    return True


def standby_display(config_path: Path | None = None) -> None:
    """Pause playback, close TV browser profile, and power off display while keeping API online."""
    global _screen_asleep

    _run_best_effort(["playerctl", "pause"])

    try:
        config = load_apps_config(config_path)
        resolved_profile = resolve_profile_dir(config.profile_dir)
    except ConfigError:
        logger.warning("Skipping browser cleanup during standby due to invalid apps.json")
    else:
        _close_profile_processes(resolved_profile, required=False)

    _clear_tracked_apps()

    set_display_power("off")
    with _state_lock:
        _screen_asleep = True


def wake_display() -> None:
    """Power display output back on without restarting the notebook."""
    global _screen_asleep
    set_display_power("on")
    with _state_lock:
        _screen_asleep = False


def suspend_system() -> None:
    _run_command(["systemctl", "suspend"])


def poweroff_system() -> None:
    _run_command(["systemctl", "poweroff"])


def get_input_status() -> tuple[SessionType, InputBackend | None, bool]:
    """Report active session type and whether its pointer/keyboard tool is installed."""
    session = detect_session_type()
    if session == "wayland":
        return session, "ydotool", shutil.which("ydotool") is not None
    if session == "x11":
        return session, "xdotool", shutil.which("xdotool") is not None
    return session, None, False


def _require_input_session() -> Literal["wayland", "x11"]:
    session = detect_session_type()
    if session in ("wayland", "x11"):
        return session
    logger.error("Cannot inject input: neither WAYLAND_DISPLAY nor DISPLAY is set")
    raise CommandExecutionError("input")


def _validate_int_range(value: int, limit: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not (-limit <= value <= limit):
        raise ValueError(f"{name} must be an integer between -{limit} and {limit}")


def move_pointer(dx: int, dy: int) -> None:
    """Move mouse cursor relative to current position (X11 xdotool / Wayland ydotool)."""
    _validate_int_range(dx, MAX_POINTER_DELTA, "dx")
    _validate_int_range(dy, MAX_POINTER_DELTA, "dy")
    if dx == 0 and dy == 0:
        return

    session = _require_input_session()
    if session == "wayland":
        _run_command(["ydotool", "mousemove", "--", str(dx), str(dy)])
    else:
        _run_command(["xdotool", "mousemove_relative", "--", str(dx), str(dy)])


def click_mouse(button: str = "left") -> None:
    """Trigger an allowlisted mouse click (left, right, middle, double)."""
    if button not in ALLOWED_MOUSE_BUTTONS:
        raise ValueError(f"Unsupported mouse button: {button}")

    session = _require_input_session()
    cmd = _YDOTOOL_CLICK_MAP[button] if session == "wayland" else _XDOTOOL_CLICK_MAP[button]
    _run_command(cmd)


def scroll_mouse(dy: int) -> None:
    """Scroll vertically: positive dy scrolls down, negative dy scrolls up."""
    _validate_int_range(dy, MAX_SCROLL_TICKS, "dy")
    if dy == 0:
        return

    session = _require_input_session()
    if session == "wayland":
        # Linux REL_WHEEL uses positive for scroll up and negative for scroll down
        _run_command(["ydotool", "mousemove", "--wheel", "--", "0", str(-dy)])
    else:
        button = "5" if dy > 0 else "4"
        _run_command(["xdotool", "click", "--repeat", str(abs(dy)), button])


def press_key(key: str) -> None:
    """Send an allowlisted navigation or media shortcut key."""
    if key not in ALLOWED_INPUT_KEYS:
        raise ValueError(f"Unsupported input key: {key}")

    session = _require_input_session()
    if session == "wayland":
        _run_command(["ydotool", "key", *_YDOTOOL_KEY_MAP[key]])
    else:
        _run_command(["xdotool", "key", "--clearmodifiers", _XDOTOOL_KEY_MAP[key]])


def type_text(text: str, *, submit: bool = False) -> None:
    """Type validated plain text without control characters into the focused window."""
    validated = validate_input_text(text)
    session = _require_input_session()
    if session == "wayland":
        _run_command(["ydotool", "type", "--key-delay", "12", "--", validated])
    else:
        _run_command(["xdotool", "type", "--clearmodifiers", "--delay", "12", "--", validated])

    if submit:
        press_key("enter")
