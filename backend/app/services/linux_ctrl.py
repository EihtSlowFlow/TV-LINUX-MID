import json
import logging
import os
import shutil
import subprocess
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from app.schemas import (
    ALLOWED_INPUT_KEYS,
    ALLOWED_MOUSE_BUTTONS,
    ALLOWED_VOLUME_DELTAS,
    MAX_POINTER_DELTA,
    MAX_SCROLL_TICKS,
    AppEntry,
    AppsConfig,
    validate_browser_bin,
    validate_http_url,
    validate_input_text,
)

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
_active_app_id: str | None = None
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
    """Reset in-memory active app and display standby flags (used in tests)."""
    global _active_app_id, _screen_asleep
    with _state_lock:
        _active_app_id = None
        _screen_asleep = False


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


def _run_command(args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Execute a system binary with shell=False and log failures server-side only."""
    binary = args[0]
    try:
        return subprocess.run(
            args,
            check=check,
            shell=False,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
        )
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


def get_active_app_id(profile_dir: str) -> str | None:
    """Return active app_id if its dedicated browser profile is still alive."""
    global _active_app_id
    with _state_lock:
        current = _active_app_id
    if current is None:
        return None

    pids = get_profile_pids(profile_dir)
    if pids is None:
        return current
    if not pids:
        with _state_lock:
            if _active_app_id == current:
                _active_app_id = None
        return None
    return current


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
    try:
        validated_browser = validate_browser_bin(browser_bin)
        validated_url = validate_http_url(url)
    except ValueError as exc:
        logger.error("Invalid browser launch arguments: %s", exc)
        raise ConfigError("Invalid browser launch configuration") from exc

    resolved_profile = resolve_profile_dir(profile_dir)
    _close_profile_processes(resolved_profile, required=True)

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


def activate_platform(
    config: AppsConfig,
    app_entry: AppEntry,
    *,
    force: bool = False,
) -> LaunchOutcome:
    """Focus the active app if already running, otherwise close previous and launch app_entry."""
    global _active_app_id, _screen_asleep

    with _state_lock:
        current_active = _active_app_id
        was_asleep = _screen_asleep

    if was_asleep:
        if _try_wake_display_best_effort():
            with _state_lock:
                _screen_asleep = False

    if not force and current_active == app_entry.id:
        pids = get_profile_pids(config.profile_dir)
        if pids:
            return "focused" if focus_platform(config.profile_dir, pids=pids) else "already_running"

    with _state_lock:
        _active_app_id = None
    open_platform(config.browser_bin, config.profile_dir, app_entry.url)
    with _state_lock:
        _active_app_id = app_entry.id
    return "launched"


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
    global _active_app_id, _screen_asleep

    _run_best_effort(["playerctl", "pause"])

    try:
        config = load_apps_config(config_path)
        resolved_profile = resolve_profile_dir(config.profile_dir)
    except ConfigError:
        logger.warning("Skipping browser cleanup during standby due to invalid apps.json")
    else:
        _close_profile_processes(resolved_profile, required=False)

    with _state_lock:
        _active_app_id = None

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
