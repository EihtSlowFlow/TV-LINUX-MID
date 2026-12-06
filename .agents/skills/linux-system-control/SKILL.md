---
name: linux-system-control
description: Use this skill when implementing or modifying Linux OS control wrappers in backend/app/services/linux_ctrl.py (browser launch, playerctl, pactl, systemctl, xdotool/ydotool).
---
# Name: Linux System Control

## Description
Use this skill for OS-level integration on the Linux notebook connected to the TV, including media playback, PipeWire/PulseAudio volume, browser kiosk/app windows, and power actions.

## Universal Rules (Mandatory)
- Always invoke external binaries using `subprocess.run([...], shell=False)` or `subprocess.Popen([...], shell=False)`. Never use `shell=True`.
- Launch the browser asynchronously (`subprocess.Popen`, detached/non-blocking) so the HTTP request returns immediately instead of hanging until the browser closes.
- Use a dedicated browser profile directory (`--user-data-dir`, e.g., `~/.tv-profile`) and close only that profile (`pkill -f`) before launching a new platform so windows do not pile up.
- Handle missing binaries (`FileNotFoundError`) and non-zero exit codes (`CalledProcessError`) gracefully without crashing the FastAPI server.
- Never assume `root` privileges; all commands must work under the logged-in desktop user session.

## Guidelines & Patterns
- Use `playerctl` (`play-pause`, `next`, `previous`) for MPRIS media control.
- Use `pactl` (`set-sink-volume @DEFAULT_SINK@`, `set-sink-mute @DEFAULT_SINK@ toggle`) for PipeWire/PulseAudio audio control.
- Use `systemctl suspend` and `systemctl poweroff` for power management.
- When expanding paths like `~/.tv-profile`, resolve them via `os.path.expanduser()` in Python rather than relying on shell expansion.
- If adding touchpad/keyboard support (v2), detect X11 (`DISPLAY` + `xdotool`) vs Wayland (`WAYLAND_DISPLAY` + `ydotool`) explicitly.

## Code Example (Minimal and Atomic)
```python
import os
import subprocess

def open_platform(browser_bin: str, profile_dir: str, url: str) -> None:
    resolved_profile = os.path.expanduser(profile_dir)
    subprocess.run(["pkill", "-f", resolved_profile], check=False)
    subprocess.Popen(
        [browser_bin, f"--user-data-dir={resolved_profile}", f"--app={url}", "--start-fullscreen"],
        start_new_session=True,
    )
```
