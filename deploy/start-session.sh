#!/usr/bin/env bash
set -euo pipefail

# Sync live desktop session variables into systemd --user and ensure tv-remote.service
# is running with the current display/audio environment (essential on Linux Mint XFCE / LightDM).
# Triggered at desktop login by ~/.config/autostart/tv-remote.desktop.

SERVICE_NAME="tv-remote.service"

# LightDM/XFCE sometimes leaves XAUTHORITY unset when using the default ~/.Xauthority file
if [[ -n "${DISPLAY:-}" && -z "${XAUTHORITY:-}" && -r "${HOME}/.Xauthority" ]]; then
  export XAUTHORITY="${HOME}/.Xauthority"
fi

if [[ -z "${XDG_SESSION_TYPE:-}" ]]; then
  if [[ -n "${WAYLAND_DISPLAY:-}" ]]; then
    export XDG_SESSION_TYPE="wayland"
  elif [[ -n "${DISPLAY:-}" ]]; then
    export XDG_SESSION_TYPE="x11"
  fi
fi

if ! command -v systemctl >/dev/null 2>&1; then
  exit 0
fi

# Wait briefly if the desktop runs autostart before the user systemd socket settles
for _ in 1 2 3 4 5; do
  if [[ -S "${XDG_RUNTIME_DIR:-}/systemd/private" ]] || systemctl --user show-environment >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

vars_to_import=()
for var_name in \
  DISPLAY \
  WAYLAND_DISPLAY \
  XAUTHORITY \
  XDG_SESSION_TYPE \
  XDG_CURRENT_DESKTOP \
  DBUS_SESSION_BUS_ADDRESS \
  PULSE_SERVER \
  YDOTOOL_SOCKET; do
  if [[ -n "${!var_name:-}" ]]; then
    vars_to_import+=("${var_name}")
  fi
done

if [[ ${#vars_to_import[@]} -gt 0 ]]; then
  systemctl --user import-environment "${vars_to_import[@]}" || true
  if command -v dbus-update-activation-environment >/dev/null 2>&1; then
    dbus-update-activation-environment --systemd "${vars_to_import[@]}" >/dev/null 2>&1 || true
  fi
fi

needs_restart=0
if ! systemctl --user is-active --quiet "${SERVICE_NAME}"; then
  needs_restart=1
else
  main_pid="$(systemctl --user show -p MainPID --value "${SERVICE_NAME}" 2>/dev/null || printf '0')"
  if [[ ! "${main_pid}" =~ ^[1-9][0-9]*$ || ! -r "/proc/${main_pid}/environ" ]]; then
    needs_restart=1
  elif command -v python3 >/dev/null 2>&1; then
    if ! python3 - "${main_pid}" <<'PY'
import os, pathlib, sys

pid = sys.argv[1]
try:
    raw = pathlib.Path(f"/proc/{pid}/environ").read_bytes()
except OSError:
    sys.exit(1)

proc_env = {}
for item in raw.split(b"\0"):
    if b"=" in item:
        key, value = item.split(b"=", 1)
        proc_env[key.decode("utf-8", "replace")] = value.decode("utf-8", "replace")

for key in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_SESSION_TYPE"):
    expected = os.environ.get(key, "")
    if expected and proc_env.get(key, "") != expected:
        sys.exit(1)

if not (proc_env.get("DISPLAY") or proc_env.get("WAYLAND_DISPLAY")):
    sys.exit(1)
PY
    then
      needs_restart=1
    fi
  else
    needs_restart=1
  fi
fi

if [[ "${needs_restart}" -eq 1 ]]; then
  systemctl --user restart "${SERVICE_NAME}"

  # Warn if EnvironmentFile= (~/.config/tv-remote.env) overrode DISPLAY/WAYLAND_DISPLAY
  new_pid="$(systemctl --user show -p MainPID --value "${SERVICE_NAME}" 2>/dev/null || printf '0')"
  if [[ "${new_pid}" =~ ^[1-9][0-9]*$ && -r "/proc/${new_pid}/environ" ]] && command -v python3 >/dev/null 2>&1; then
    python3 - "${new_pid}" <<'PY' || true
import os, pathlib, sys
raw = pathlib.Path(f"/proc/{sys.argv[1]}/environ").read_bytes()
proc_env = {}
for item in raw.split(b"\0"):
    if b"=" in item:
        k, v = item.split(b"=", 1)
        proc_env[k.decode("utf-8", "replace")] = v.decode("utf-8", "replace")
for key in ("DISPLAY", "WAYLAND_DISPLAY"):
    expected = os.environ.get(key, "")
    actual = proc_env.get(key, "")
    if expected and actual != expected:
        print(
            f"[WARN] {key} in tv-remote.service is {actual!r}, expected {expected!r}. "
            f"Check ~/.config/tv-remote.env for a hardcoded {key}= override.",
            file=sys.stderr,
        )
PY
  fi
fi

