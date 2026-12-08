#!/usr/bin/env bash
set -euo pipefail

# Sync live desktop session variables into systemd --user, ensure tv-remote.service
# is running with the current display/audio environment, and show a non-blocking
# desktop notification once /api/health responds (Linux Mint XFCE / Kubuntu / Lubuntu).
# Triggered at desktop login by ~/.config/autostart/tv-remote.desktop.

SERVICE_NAME="tv-remote.service"
HEALTH_URL="http://127.0.0.1:8000/api/health"
SHOW_NOTIFY=1

for arg in "$@"; do
  case "${arg}" in
    --no-notify)
      SHOW_NOTIFY=0
      ;;
  esac
done

send_notification() {
  local urgency="$1"
  local icon="$2"
  local timeout_ms="$3"
  local title="$4"
  local body="$5"

  [[ "${SHOW_NOTIFY}" -eq 1 ]] || return 0
  command -v notify-send >/dev/null 2>&1 || return 0

  notify-send \
    --app-name="Linux TV Remote" \
    --urgency="${urgency}" \
    --icon="${icon}" \
    --expire-time="${timeout_ms}" \
    "${title}" \
    "${body}" >/dev/null 2>&1 || true
}

wait_for_health() {
  local attempt
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    if command -v python3 >/dev/null 2>&1; then
      if python3 - "${HEALTH_URL}" <<'PY' >/dev/null 2>&1
import json, sys, urllib.request
with urllib.request.urlopen(sys.argv[1], timeout=1.5) as resp:
    data = json.loads(resp.read().decode("utf-8", "replace"))
    sys.exit(0 if resp.status == 200 and data.get("status") == "ok" else 1)
PY
      then
        return 0
      fi
    elif command -v curl >/dev/null 2>&1; then
      if curl -fsS --max-time 1.5 "${HEALTH_URL}" 2>/dev/null | grep -q '"ok"'; then
        return 0
      fi
    fi
    sleep 1
  done
  return 1
}

get_primary_ipv4() {
  local ips ip
  ips="$(hostname -I 2>/dev/null || true)"
  for ip in ${ips}; do
    if [[ "${ip}" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ && "${ip}" != 127.* ]]; then
      printf '%s' "${ip}"
      return 0
    fi
  done
  return 1
}

wait_for_lan_ip() {
  local attempt ip
  for attempt in 1 2 3 4 5; do
    if ip="$(get_primary_ipv4)"; then
      printf '%s' "${ip}"
      return 0
    fi
    sleep 1
  done
  return 1
}

check_display_mismatch() {
  local pid="$1"
  [[ "${pid}" =~ ^[1-9][0-9]*$ && -r "/proc/${pid}/environ" ]] || return 0
  command -v python3 >/dev/null 2>&1 || return 0

  python3 - "${pid}" <<'PY'
import os, pathlib, sys
try:
    raw = pathlib.Path(f"/proc/{sys.argv[1]}/environ").read_bytes()
except OSError:
    sys.exit(0)
proc_env = {}
for item in raw.split(b"\0"):
    if b"=" in item:
        k, v = item.split(b"=", 1)
        proc_env[k.decode("utf-8", "replace")] = v.decode("utf-8", "replace")
mismatches = []
for key in ("DISPLAY", "WAYLAND_DISPLAY"):
    expected = os.environ.get(key, "")
    actual = proc_env.get(key, "")
    if expected and actual != expected:
        mismatches.append(f"{key}={actual!r} (esperado {expected!r})")
if mismatches:
    print(", ".join(mismatches))
    sys.exit(1)
PY
}

# LightDM/XFCE sometimes leaves XAUTHORITY unset when using the default ~/.Xauthority file
if [[ -n "${DISPLAY:-}" && -z "${XAUTHORITY:-}" && -r "${HOME}/.Xauthority" ]]; then
  export XAUTHORITY="${HOME}/.Xauthority"
fi

# Populate user D-Bus socket when invoked manually over SSH so notify-send reaches the TV session
if [[ -z "${DBUS_SESSION_BUS_ADDRESS:-}" && -S "/run/user/$(id -u)/bus" ]]; then
  export DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$(id -u)/bus"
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
  systemctl --user restart "${SERVICE_NAME}" || true
fi

active_pid="$(systemctl --user show -p MainPID --value "${SERVICE_NAME}" 2>/dev/null || printf '0')"
mismatch_info=""
if ! mismatch_info="$(check_display_mismatch "${active_pid}")"; then
  printf '[WARN] Display mismatch in %s: %s. Check ~/.config/tv-remote.env.\n' \
    "${SERVICE_NAME}" "${mismatch_info}" >&2
fi

if ! wait_for_health; then
  send_notification \
    "critical" \
    "dialog-error" \
    15000 \
    "Linux TV Remote no pudo iniciar" \
    "El servidor no respondió en el puerto 8000. Revisá: ./deploy/install.sh --check"
  exit 1
fi

host_name="$(hostname 2>/dev/null | tr '[:upper:]' '[:lower:]')"
lan_ip="$(wait_for_lan_ip || true)"

if [[ -n "${mismatch_info}" ]]; then
  send_notification \
    "normal" \
    "dialog-warning" \
    12000 \
    "Linux TV Remote iniciado con advertencia" \
    "Revisá ~/.config/tv-remote.env (${mismatch_info})"
  exit 0
fi

notify_body="Abrí en tu celular:"
if [[ -n "${host_name}" ]]; then
  notify_body+=$'\n'"http://${host_name}.local:8000"
fi
if [[ -n "${lan_ip}" ]]; then
  notify_body+=$'\n'"http://${lan_ip}:8000"
else
  notify_body+=$'\n'"(esperando conexión Wi-Fi…)"
fi

send_notification \
  "normal" \
  "video-display" \
  10000 \
  "Linux TV Remote listo" \
  "${notify_body}"
