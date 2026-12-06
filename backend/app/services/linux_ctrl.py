import json
import logging
import os
import subprocess
from pathlib import Path

from pydantic import ValidationError

from app.schemas import (
    ALLOWED_VOLUME_DELTAS,
    AppEntry,
    AppsConfig,
    validate_browser_bin,
    validate_http_url,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "apps.json"
COMMAND_TIMEOUT_SECONDS = 5
DEFAULT_AUDIO_SINK = "@DEFAULT_SINK@"


class LinuxControlError(RuntimeError):
    """Base error raised by Linux OS integration wrappers."""


class ConfigError(LinuxControlError):
    """Raised when apps.json is missing, unreadable, or invalid."""


class CommandNotFoundError(LinuxControlError):
    """Raised when a required external binary is not installed."""


class CommandExecutionError(LinuxControlError):
    """Raised when an external command exits with an error or times out."""


def resolve_profile_dir(profile_dir: str) -> str:
    """Expand and guard the dedicated browser profile directory used with pkill -f."""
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


def open_platform(browser_bin: str, profile_dir: str, url: str) -> None:
    """Close any previous dedicated-profile TV browser instance and open url in fullscreen app mode."""
    try:
        validated_browser = validate_browser_bin(browser_bin)
        validated_url = validate_http_url(url)
    except ValueError as exc:
        logger.error("Invalid browser launch arguments: %s", exc)
        raise ConfigError("Invalid browser launch configuration") from exc

    resolved_profile = resolve_profile_dir(profile_dir)

    # pkill returns 1 when no previous TV browser instance is running
    pkill_result = _run_command(["pkill", "-f", resolved_profile], check=False)
    if pkill_result.returncode not in (0, 1):
        logger.warning(
            "pkill exited with unexpected code %s: %s",
            pkill_result.returncode,
            (pkill_result.stderr or "").strip(),
        )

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


def suspend_system() -> None:
    _run_command(["systemctl", "suspend"])


def poweroff_system() -> None:
    _run_command(["systemctl", "poweroff"])

