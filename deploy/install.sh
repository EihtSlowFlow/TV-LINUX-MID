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
USER_SYSTEMD_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}/systemd/user"
INSTALLED_UNIT="${USER_SYSTEMD_DIR}/tv-remote.service"
SERVICE_NAME="tv-remote.service"

SKIP_APT=0
SKIP_BUILD=0
CONFIGURE_UFW=0

usage() {
  cat <<'EOF'
Usage: ./deploy/install.sh [OPTIONS]

Install or update Linux TV Remote for the current desktop user.
Safe to re-run: preserves backend/config/apps.json and existing virtual environments.

Options:
  --skip-apt       Skip system package installation and avahi-daemon setup
  --skip-build     Skip frontend npm install and production build
  --configure-ufw  Allow TCP port 8000 from private LAN (192.168.0.0/16) if ufw is active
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

install_user_service() {
  if [[ ! -f "${UNIT_TEMPLATE}" ]]; then
    log_error "Service template not found: ${UNIT_TEMPLATE}"
    exit 1
  fi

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
rendered = template.replace("%h/linux-tv-remote", sys.argv[2])
pathlib.Path(sys.argv[3]).write_text(rendered, encoding="utf-8")
PY
  chmod 0644 "${tmp_unit}"
  mv -f "${tmp_unit}" "${INSTALLED_UNIT}"
  log_info "Installed user unit: ${INSTALLED_UNIT}"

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
  local vars_to_import=()
  local var_name
  for var_name in DISPLAY WAYLAND_DISPLAY XDG_SESSION_TYPE PULSE_SERVER YDOTOOL_SOCKET; do
    if [[ -n "${!var_name:-}" ]]; then
      vars_to_import+=("${var_name}")
    fi
  done
  if [[ ${#vars_to_import[@]} -gt 0 ]]; then
    systemctl --user import-environment "${vars_to_import[@]}" || true
  fi

  systemctl --user enable "${SERVICE_NAME}"
  systemctl --user restart "${SERVICE_NAME}"
  log_info "Enabled and started ${SERVICE_NAME}."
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
  printf '\nOpen from your phone on the same Wi-Fi (use explicit http://, not https://):\n'
  printf '  - http://%s.local:8000\n' "${host_name,,}"
  if [[ -n "${lan_ip}" ]]; then
    printf '  - http://%s:8000\n' "${lan_ip}"
  fi
  printf '\nUseful commands:\n'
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
  printf '\nTip: See README.md to configure closed-lid operation (logind.conf) and auto-login.\n'
}

main() {
  parse_args "$@"
  check_not_root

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
