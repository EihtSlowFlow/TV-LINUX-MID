#!/usr/bin/env bash
set -euo pipefail

# Idempotent installer for Linux TV Remote (Linux Mint XFCE / Kubuntu / Lubuntu).
# Must run as the regular desktop user so systemd --user inherits display and audio.

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
BACKEND_DIR="${REPO_DIR}/backend"
FRONTEND_DIR="${REPO_DIR}/frontend"
VENV_DIR="${BACKEND_DIR}/.venv"
UNIT_TEMPLATE="${SCRIPT_DIR}/tv-remote.service"
SESSION_SCRIPT="${SCRIPT_DIR}/start-session.sh"
CONFIG_BASE="${XDG_CONFIG_HOME:-${HOME}/.config}"
USER_SYSTEMD_DIR="${CONFIG_BASE}/systemd/user"
INSTALLED_UNIT="${USER_SYSTEMD_DIR}/tv-remote.service"
AUTOSTART_DIR="${CONFIG_BASE}/autostart"
INSTALLED_AUTOSTART="${AUTOSTART_DIR}/tv-remote.desktop"
ENV_FILE="${HOME}/.config/tv-remote.env"
SERVICE_NAME="tv-remote.service"

SKIP_APT=0
SKIP_BUILD=0
CONFIGURE_UFW=0
CHECK_ONLY=0

usage() {
  cat <<'EOF'
Usage: ./deploy/install.sh [OPTIONS]

Install or update Linux TV Remote for the current desktop user.
Safe to re-run: preserves backend/config/apps.json and existing virtual environments.

Options:
  --skip-apt       Skip system package installation and avahi-daemon setup
  --skip-build     Skip frontend npm install and production build
  --configure-ufw  Allow TCP port 8000 from private LAN (192.168.0.0/16) if ufw is active
  --check          Run read-only autostart, environment, and endpoint diagnostics
  -h, --help       Show this help message
EOF
}

log_info() {
  printf '[INFO] %s\n' "$*"
}

log_warn() {
  printf '[WARN] %s\n' "$*" >&2
}

log_error() {
  printf '[ERROR] %s\n' "$*" >&2
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --skip-apt)
        SKIP_APT=1
        ;;
      --skip-build)
        SKIP_BUILD=1
        ;;
      --configure-ufw)
        CONFIGURE_UFW=1
        ;;
      --check)
        CHECK_ONLY=1
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        log_error "Unknown option: $1"
        usage >&2
        exit 1
        ;;
    esac
    shift
  done
}

detect_session_type() {
  local hint="${XDG_SESSION_TYPE:-}"
  hint="${hint,,}"
  if [[ -n "${WAYLAND_DISPLAY:-}" || "${hint}" == "wayland" ]]; then
    printf 'wayland'
  elif [[ -n "${DISPLAY:-}" || "${hint}" == "x11" ]]; then
    printf 'x11'
  else
    printf 'unknown'
  fi
}

check_not_root() {
  if [[ "${EUID}" -eq 0 ]]; then
    log_error "Do not run this script as root or with sudo."
    log_error "Run './deploy/install.sh' as your desktop user so systemd --user inherits display and audio."
    exit 1
  fi
}

check_python_version() {
  if ! command -v python3 >/dev/null 2>&1; then
    log_error "python3 is not installed. Re-run without --skip-apt or install Python 3.11+."
    exit 1
  fi

  if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
    local found
    found="$(python3 --version 2>&1 || true)"
    log_error "Python 3.11+ is required (found: ${found})."
    exit 1
  fi
}

node_meets_minimum() {
  command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1 || return 1
  node -e '
    const [maj, min] = process.versions.node.split(".").map(Number);
    const ok = (maj === 20 && min >= 19) || maj >= 21;
    process.exit(ok ? 0 : 1);
  '
}

apt_nodejs_meets_minimum() {
  command -v apt-cache >/dev/null 2>&1 || return 1
  local candidate
  candidate="$(apt-cache policy nodejs 2>/dev/null | awk '/Candidate:|Candidato:/ {print $2; exit}')"
  [[ -n "${candidate}" && "${candidate}" != "(none)" && "${candidate}" != "(ninguno)" ]] || return 1
  python3 - "${candidate}" <<'PY'
import re, sys
match = re.match(r"^(?:\d+:)?(\d+)\.(\d+)", sys.argv[1])
if not match:
    sys.exit(1)
maj, min_v = int(match.group(1)), int(match.group(2))
sys.exit(0 if (maj == 20 and min_v >= 19) or maj >= 21 else 1)
PY
}

install_system_packages() {
  local session="$1"

  if ! command -v apt-get >/dev/null 2>&1; then
    log_warn "apt-get not found. Install manually: python3-venv, playerctl, pulseaudio-utils, avahi-daemon, and xdotool (X11) or ydotool (Wayland)."
    return 0
  fi

  local packages=(
    python3-venv
    python3-pip
    playerctl
    pulseaudio-utils
    avahi-daemon
    libnotify-bin
    procps
    curl
  )

  if [[ "${session}" == "wayland" ]]; then
    packages+=(ydotool)
    log_info "Detected Wayland session; including ydotool."
  else
    packages+=(xdotool x11-xserver-utils)
    log_info "Including X11 control packages (xdotool, x11-xserver-utils)."
  fi

  log_info "Updating apt package index and installing system prerequisites (sudo required)..."
  sudo apt-get update

  if [[ "${SKIP_BUILD}" -eq 0 ]] && ! node_meets_minimum && apt_nodejs_meets_minimum; then
    packages+=(nodejs npm)
    log_info "Compatible Node.js candidate found in apt; including nodejs and npm."
  fi

  sudo apt-get install -y "${packages[@]}"

  if command -v systemctl >/dev/null 2>&1; then
    log_info "Enabling avahi-daemon for .local mDNS discovery..."
    sudo systemctl enable --now avahi-daemon
  fi
}

check_browser_installed() {
  local bin
  for bin in google-chrome chromium chromium-browser brave-browser; do
    if command -v "${bin}" >/dev/null 2>&1; then
      log_info "Found browser binary: ${bin} ($(command -v "${bin}"))"
      return 0
    fi
  done

  log_warn "No Chromium-based browser found (google-chrome / chromium / brave-browser)."
  log_warn "For Widevine DRM (Netflix, Crunchyroll, Spotify), install the official Google Chrome .deb package."
  log_warn "If you install another browser, update 'browser_bin' in backend/config/apps.json."
}

setup_backend() {
  check_python_version

  if [[ ! -f "${BACKEND_DIR}/config/apps.json" ]]; then
    log_error "Missing ${BACKEND_DIR}/config/apps.json."
    exit 1
  fi

  if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
    log_info "Creating Python virtual environment at ${VENV_DIR}..."
    python3 -m venv "${VENV_DIR}"
  else
    log_info "Reusing existing Python virtual environment at ${VENV_DIR}."
  fi

  log_info "Installing Python runtime dependencies from backend/requirements.txt..."
  "${VENV_DIR}/bin/pip" install --upgrade pip
  "${VENV_DIR}/bin/pip" install -r "${BACKEND_DIR}/requirements.txt"
}

build_frontend() {
  if ! node_meets_minimum; then
    if [[ -f "${FRONTEND_DIR}/dist/index.html" ]]; then
      log_warn "Node.js 20.19+ / 22+ is not installed; keeping existing prebuilt frontend/dist/."
      return 0
    fi
    log_error "Node.js 20.19+ (or 22+ LTS) is required by Vite 8 to build frontend/dist/."
    log_error "Install Node 22 (e.g. 'curl -fsSL https://deb.nodesource.com/setup_22.x | sudo bash - && sudo apt-get install -y nodejs')"
    log_error "or copy a prebuilt frontend/dist/ directory and re-run with --skip-build."
    exit 1
  fi

  log_info "Installing frontend dependencies and building production PWA..."
  (
    cd "${FRONTEND_DIR}"
    if [[ -f package-lock.json ]]; then
      npm ci
    else
      npm install
    fi
    npm run build
  )
}

configure_ufw_lan() {
  if ! command -v ufw >/dev/null 2>&1; then
    log_warn "ufw is not installed; skipping firewall configuration."
    return 0
  fi

  if sudo ufw status 2>/dev/null | grep -qiE 'status:\s*(active|activo)'; then
    log_info "Allowing TCP port 8000 from private LAN (192.168.0.0/16) in ufw..."
    sudo ufw allow from 192.168.0.0/16 to any port 8000 proto tcp comment 'Linux TV Remote LAN'
  else
    log_info "ufw is inactive; no firewall rule added."
  fi
}

install_autostart_entry() {
  if [[ ! -f "${SESSION_SCRIPT}" ]]; then
    log_warn "Session sync helper not found (${SESSION_SCRIPT}); skipping XDG autostart entry."
    return 0
  fi

  chmod +x "${SESSION_SCRIPT}"
  mkdir -p "${AUTOSTART_DIR}"

  local tmp_desktop
  tmp_desktop="$(mktemp "${AUTOSTART_DIR}/tv-remote.desktop.tmp.XXXXXX")"
  python3 - "${SESSION_SCRIPT}" "${tmp_desktop}" <<'PY'
import pathlib, sys

script_path = sys.argv[1]
escaped_exec = (
    script_path.replace("\\", "\\\\")
    .replace('"', '\\"')
    .replace("$", "\\$")
    .replace("`", "\\`")
)
exec_value = f'"{escaped_exec}"' if any(ch.isspace() for ch in script_path) else escaped_exec
content = (
    "[Desktop Entry]\n"
    "Type=Application\n"
    "Version=1.0\n"
    "Name=Linux TV Remote Session Sync\n"
    "Comment=Import desktop display and audio environment for tv-remote.service\n"
    f"TryExec={script_path}\n"
    f"Exec={exec_value}\n"
    "Terminal=false\n"
    "NoDisplay=true\n"
    "Hidden=false\n"
    "X-GNOME-Autostart-enabled=true\n"
    "X-KDE-autostart-phase=2\n"
)
pathlib.Path(sys.argv[2]).write_text(content, encoding="utf-8")
PY
  chmod 0644 "${tmp_desktop}"
  mv -f "${tmp_desktop}" "${INSTALLED_AUTOSTART}"
  log_info "Installed XDG autostart hook: ${INSTALLED_AUTOSTART}"
}

sanitize_stale_display_overrides() {
  [[ -f "${ENV_FILE}" && -w "${ENV_FILE}" ]] || return 0
  # Only prune hardcoded display overrides when running inside a live desktop session
  [[ -n "${DISPLAY:-}" || -n "${WAYLAND_DISPLAY:-}" ]] || return 0
  command -v python3 >/dev/null 2>&1 || return 0

  python3 - "${ENV_FILE}" <<'PY'
import os, pathlib, re, sys

env_path = pathlib.Path(sys.argv[1])
original = env_path.read_text(encoding="utf-8")
pattern = re.compile(r"^(\s*)(DISPLAY|WAYLAND_DISPLAY|XAUTHORITY)\s*=\s*(.*)$")

updated_lines = []
changed = []
for line in original.splitlines(keepends=True):
    stripped = line.rstrip("\r\n")
    newline = line[len(stripped):]
    match = pattern.match(stripped)
    if match:
        key = match.group(2)
        raw_val = match.group(3).strip().strip('"').strip("'")
        live_val = os.environ.get(key, "")
        malformed = key == "DISPLAY" and raw_val != "" and ":" not in raw_val
        stale = bool(live_val) and raw_val != live_val
        if malformed or stale:
            updated_lines.append(
                f"# {stripped}  # auto-disabled by install.sh (synced by start-session.sh){newline}"
            )
            changed.append(f"{key}={raw_val!r}")
            continue
    updated_lines.append(line)

if changed:
    mode = env_path.stat().st_mode & 0o777
    tmp_path = env_path.with_name(env_path.name + ".tmp")
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.writelines(updated_lines)
    os.replace(tmp_path, env_path)
    print(
        f"[WARN] Commented out stale display override(s) in {env_path}: {', '.join(changed)}",
        file=sys.stderr,
    )
PY
}

install_user_service() {
  if [[ ! -f "${UNIT_TEMPLATE}" ]]; then
    log_error "Service template not found: ${UNIT_TEMPLATE}"
    exit 1
  fi

  sanitize_stale_display_overrides

  local unit_repo_dir="${REPO_DIR}"
  if [[ "${REPO_DIR}" == "${HOME}" ]]; then
    unit_repo_dir="%h"
  elif [[ "${REPO_DIR}" == "${HOME}/"* ]]; then
    unit_repo_dir="%h/${REPO_DIR#"${HOME}/"}"
  fi

  mkdir -p "${USER_SYSTEMD_DIR}"

  local tmp_unit
  tmp_unit="$(mktemp "${USER_SYSTEMD_DIR}/${SERVICE_NAME}.tmp.XXXXXX")"
  python3 - "${UNIT_TEMPLATE}" "${unit_repo_dir}" "${tmp_unit}" <<'PY'
import pathlib, sys

template = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
unit_repo = sys.argv[2]
lines = []
for line in template.splitlines():
    if line.startswith("ExecStart=") and any(ch.isspace() for ch in unit_repo):
        prefix = "%h/linux-tv-remote/backend/.venv/bin/uvicorn"
        quoted = f'"{unit_repo}/backend/.venv/bin/uvicorn"'
        line = line.replace(prefix, quoted, 1)
    else:
        line = line.replace("%h/linux-tv-remote", unit_repo)
    lines.append(line)
pathlib.Path(sys.argv[3]).write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
  chmod 0644 "${tmp_unit}"
  mv -f "${tmp_unit}" "${INSTALLED_UNIT}"
  log_info "Installed user unit: ${INSTALLED_UNIT}"

  install_autostart_entry

  if ! command -v systemctl >/dev/null 2>&1; then
    log_warn "systemctl not found; start the backend manually with uvicorn."
    return 0
  fi

  if ! systemctl --user daemon-reload >/dev/null 2>&1; then
    log_warn "Could not reach the systemd --user manager (are you running over SSH without a desktop session?)."
    log_warn "Run inside your desktop terminal:"
    log_warn "  systemctl --user daemon-reload && systemctl --user enable --now ${SERVICE_NAME}"
    return 0
  fi

  # Forward available desktop session variables to systemd --user before restarting
  if [[ -n "${DISPLAY:-}" && -z "${XAUTHORITY:-}" && -r "${HOME}/.Xauthority" ]]; then
    export XAUTHORITY="${HOME}/.Xauthority"
  fi
  local vars_to_import=()
  local var_name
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

  systemctl --user enable "${SERVICE_NAME}"
  systemctl --user restart "${SERVICE_NAME}"

  local attempt
  for attempt in 1 2 3; do
    if systemctl --user is-active --quiet "${SERVICE_NAME}"; then
      log_info "Enabled and started ${SERVICE_NAME}."
      return 0
    fi
    sleep 1
  done

  log_warn "${SERVICE_NAME} is not active after restart. Recent logs:"
  journalctl --user -u "${SERVICE_NAME}" --no-pager -n 15 >&2 || true
}

run_diagnostics() {
  local pretty_os="unknown"
  if [[ -r /etc/os-release ]]; then
    pretty_os="$(awk -F= '/^PRETTY_NAME=/ {gsub(/"/, "", $2); print $2; exit}' /etc/os-release)"
  fi

  printf '========================================\n'
  printf ' Linux TV Remote diagnostics (--check)\n'
  printf '========================================\n'
  printf 'OS:               %s\n' "${pretty_os}"
  printf 'Desktop:          %s\n' "${XDG_CURRENT_DESKTOP:-unset}"
  printf 'Session detected: %s\n' "$(detect_session_type)"
  printf 'Shell env:        DISPLAY=%s WAYLAND_DISPLAY=%s XAUTHORITY=%s XDG_SESSION_TYPE=%s\n' \
    "${DISPLAY:-<unset>}" "${WAYLAND_DISPLAY:-<unset>}" "${XAUTHORITY:-<unset>}" "${XDG_SESSION_TYPE:-<unset>}"
  printf 'Repo path:        %s\n' "${REPO_DIR}"
  printf 'Venv uvicorn:     %s\n' "$(test -x "${VENV_DIR}/bin/uvicorn" && echo 'OK' || echo 'MISSING')"
  printf 'apps.json:        %s\n' "$(test -f "${BACKEND_DIR}/config/apps.json" && echo 'OK' || echo 'MISSING')"
  printf 'frontend/dist:    %s\n' "$(test -f "${FRONTEND_DIR}/dist/index.html" && echo 'OK' || echo 'MISSING')"
  printf 'User unit file:   %s\n' "$(test -f "${INSTALLED_UNIT}" && echo "${INSTALLED_UNIT} (OK)" || echo 'MISSING')"
  printf 'Autostart hook:   %s\n' "$(test -f "${INSTALLED_AUTOSTART}" && echo "${INSTALLED_AUTOSTART} (OK)" || echo 'MISSING')"
  printf 'Session script:   %s\n' "$(test -x "${SESSION_SCRIPT}" && echo 'OK' || echo 'MISSING/NOT EXECUTABLE')"
  printf 'Env override:     %s\n' "$(test -f "${ENV_FILE}" && echo "${ENV_FILE} (present)" || echo 'none')"
  if [[ -f "${BACKEND_DIR}/app/services/memory_profile.py" ]] && command -v python3 >/dev/null 2>&1; then
    local perf_line
    perf_line="$(python3 - "${BACKEND_DIR}/app/services/memory_profile.py" "${BACKEND_DIR}/config/apps.json" <<'PY' 2>/dev/null || echo 'unavailable'
import importlib.util, json, pathlib, sys
spec = importlib.util.spec_from_file_location("memory_profile", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
sys.modules["memory_profile"] = mod
spec.loader.exec_module(mod)
mode = "auto"
override = None
cfg_path = pathlib.Path(sys.argv[2])
if cfg_path.is_file():
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            raw_mode = data.get("performance_preset", "auto")
            if raw_mode in ("auto", "eco", "balanced", "performance"):
                mode = raw_mode
            raw_max = data.get("max_open_apps")
            if isinstance(raw_max, int) and not isinstance(raw_max, bool) and 1 <= raw_max <= 8:
                override = raw_max
    except (OSError, json.JSONDecodeError):
        pass
profile = mod.resolve_performance_profile(mode, override)
ram = f"{profile.total_ram_mb} MiB" if profile.total_ram_mb is not None else "unknown"
print(f"RAM={ram} mode={profile.configured_mode} preset={profile.preset} max_open_apps={profile.max_open_apps}")
PY
)"
    printf 'Performance:      %s\n' "${perf_line}"
  fi

  printf '\nSystem binaries:\n'
  local bin
  for bin in google-chrome chromium chromium-browser brave-browser playerctl pactl pgrep pkill xdotool xset ydotool kscreen-doctor; do
    if command -v "${bin}" >/dev/null 2>&1; then
      printf '  %-16s %s\n' "${bin}" "$(command -v "${bin}")"
    else
      printf '  %-16s missing\n' "${bin}"
    fi
  done

  printf '\nNetwork / mDNS:\n'
  printf '  hostname:        %s (.local -> http://%s.local:8000)\n' "$(hostname 2>/dev/null || echo unknown)" "$(hostname 2>/dev/null | tr '[:upper:]' '[:lower:]')"
  printf '  LAN IPs:         %s\n' "$(hostname -I 2>/dev/null || echo '<none>')"
  if command -v systemctl >/dev/null 2>&1; then
    printf '  avahi-daemon:    %s\n' "$(systemctl is-active avahi-daemon 2>/dev/null || echo unknown)"
  fi

  if [[ -d /etc/lightdm ]]; then
    local autologin
    autologin="$(grep -RhsE '^\s*autologin-user\s*=' /etc/lightdm 2>/dev/null | head -n 1 || true)"
    printf '  LightDM login:   %s\n' "${autologin:-no autologin-user= found in readable config}"
  fi

  printf '\nsystemd --user (%s):\n' "${SERVICE_NAME}"
  if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    local enabled active main_pid
    enabled="$(systemctl --user is-enabled "${SERVICE_NAME}" 2>/dev/null || true)"
    active="$(systemctl --user is-active "${SERVICE_NAME}" 2>/dev/null || true)"
    main_pid="$(systemctl --user show -p MainPID --value "${SERVICE_NAME}" 2>/dev/null || printf '0')"
    printf '  enabled:         %s\n' "${enabled:-unknown}"
    printf '  active:          %s (MainPID=%s)\n' "${active:-unknown}" "${main_pid}"

    if [[ -r "${ENV_FILE}" ]]; then
      local overridden_keys
      overridden_keys="$(grep -oE '^[[:space:]]*(DISPLAY|WAYLAND_DISPLAY|XAUTHORITY)[[:space:]]*=' "${ENV_FILE}" 2>/dev/null | tr '\n' ' ' || true)"
      if [[ -n "${overridden_keys}" ]]; then
        printf '  [WARN] %s overrides: %s(this replaces live session values synced by start-session.sh!)\n' "${ENV_FILE}" "${overridden_keys}"
      fi
    fi

    if [[ "${main_pid}" =~ ^[1-9][0-9]*$ && -r "/proc/${main_pid}/environ" ]] && command -v python3 >/dev/null 2>&1; then
      python3 - "${main_pid}" <<'PY'
import os, pathlib, sys
raw = pathlib.Path(f"/proc/{sys.argv[1]}/environ").read_bytes()
env = {}
for item in raw.split(b"\0"):
    if b"=" in item:
        k, v = item.split(b"=", 1)
        env[k.decode("utf-8", "replace")] = v.decode("utf-8", "replace")
for key in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_SESSION_TYPE", "YDOTOOL_SOCKET"):
    print(f"  proc {key + ':':<18} {env.get(key, '<unset>')}")
print(f"  proc {'TV_REMOTE_PIN:':<18} {'<set>' if env.get('TV_REMOTE_PIN', '').strip() else '<unset>'}")
proc_disp = env.get("DISPLAY", "")
shell_disp = os.environ.get("DISPLAY", "")
if not (proc_disp or env.get("WAYLAND_DISPLAY")):
    print("  [WARN] Service has neither DISPLAY nor WAYLAND_DISPLAY; run ./deploy/start-session.sh")
elif proc_disp and ":" not in proc_disp:
    print(f"  [WARN] proc DISPLAY ({proc_disp!r}) looks malformed (missing ':'); remove DISPLAY= from ~/.config/tv-remote.env")
elif shell_disp and proc_disp and proc_disp != shell_disp:
    print(f"  [WARN] proc DISPLAY ({proc_disp!r}) != shell DISPLAY ({shell_disp!r}); check ~/.config/tv-remote.env or run ./deploy/start-session.sh")
PY
    fi

    if [[ "${active}" != "active" ]]; then
      printf '\nRecent journal logs (current boot):\n'
      journalctl --user -u "${SERVICE_NAME}" -b --no-pager -n 15 2>/dev/null || true
    fi
  else
    printf '  Cannot reach systemd --user manager from this shell.\n'
  fi

  printf '\nLocal HTTP check:\n'
  if command -v python3 >/dev/null 2>&1; then
    python3 - <<'PY'
import urllib.error, urllib.request
for path in ("/api/health", "/api/auth/status"):
    url = f"http://127.0.0.1:8000{path}"
    try:
        with urllib.request.urlopen(url, timeout=2) as resp:
            print(f"  GET {path:<18} -> {resp.status} {resp.read().decode('utf-8', 'replace')}")
    except Exception as exc:
        print(f"  GET {path:<18} -> FAILED ({exc})")
PY
  fi
}

print_summary() {
  local session="$1"
  local host_name lan_ip
  host_name="$(hostname 2>/dev/null || printf 'localhost')"
  lan_ip="$(hostname -I 2>/dev/null | awk '{print $1}')"

  printf '\n========================================\n'
  printf ' Linux TV Remote installation complete\n'
  printf '========================================\n'
  printf 'Repo path:   %s\n' "${REPO_DIR}"
  printf 'Config file: %s (preserved)\n' "${BACKEND_DIR}/config/apps.json"
  printf 'Service:     %s (systemd --user)\n' "${INSTALLED_UNIT}"
  printf 'Autostart:   %s (desktop env sync)\n' "${INSTALLED_AUTOSTART}"
  printf '\nOpen from your phone on the same Wi-Fi (use explicit http://, not https://):\n'
  printf '  - http://%s.local:8000\n' "${host_name,,}"
  if [[ -n "${lan_ip}" ]]; then
    printf '  - http://%s:8000\n' "${lan_ip}"
  fi
  printf '\nUseful commands:\n'
  printf '  ./deploy/install.sh --check\n'
  printf '  systemctl --user status %s\n' "${SERVICE_NAME}"
  printf '  journalctl --user -u %s -f\n' "${SERVICE_NAME}"

  if [[ "${session}" == "wayland" ]]; then
    printf '\nWayland note (touchpad/keyboard):\n'
    printf '  ydotool 1.0+ requires the ydotoold daemon running with socket access.\n'
    printf '  See README.md for udev/ydotoold setup instructions.\n'
  fi

  if [[ "${CONFIGURE_UFW}" -eq 0 ]]; then
    printf '\nFirewall reminder:\n'
    printf '  If ufw is active, re-run with --configure-ufw or run:\n'
    printf '  sudo ufw allow from 192.168.0.0/16 to any port 8000 proto tcp\n'
  fi
  printf '\nTip: See README.md to configure closed-lid operation (logind.conf), Wi-Fi auto-connect, and auto-login.\n'
}

main() {
  parse_args "$@"
  check_not_root

  if [[ "${CHECK_ONLY}" -eq 1 ]]; then
    run_diagnostics
    exit 0
  fi

  local session
  session="$(detect_session_type)"
  log_info "Installing Linux TV Remote from ${REPO_DIR} (session: ${session})"

  if [[ "${SKIP_APT}" -eq 0 ]]; then
    install_system_packages "${session}"
  else
    log_info "Skipping apt package installation (--skip-apt)."
  fi

  check_browser_installed
  setup_backend

  if [[ "${SKIP_BUILD}" -eq 0 ]]; then
    build_frontend
  else
    log_info "Skipping frontend build (--skip-build)."
    if [[ ! -f "${FRONTEND_DIR}/dist/index.html" ]]; then
      log_warn "frontend/dist/index.html is missing; FastAPI will only serve /api/* until built."
    fi
  fi

  if [[ "${CONFIGURE_UFW}" -eq 1 ]]; then
    configure_ufw_lan
  fi

  install_user_service
  print_summary "${session}"
}

main "$@"
