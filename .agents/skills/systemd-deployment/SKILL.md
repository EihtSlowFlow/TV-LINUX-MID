---
name: systemd-deployment
description: Use this skill when creating or modifying deploy/tv-remote.service, deploy/install.sh, mDNS/avahi setup, or Linux desktop session startup configuration.
---
# Name: Linux User Systemd & Deployment

## Description
Use this skill for deploying and auto-starting the Linux TV Remote backend on the target Linux notebook.

## Universal Rules (Mandatory)
- Always target user-level systemd (`~/.config/systemd/user/tv-remote.service`, managed via `systemctl --user`), never system-level `root` systemd, so the process inherits `DISPLAY` / `WAYLAND_DISPLAY` and the user audio socket.
- Order the service after `graphical-session.target` and `network-online.target`.
- Keep `deploy/install.sh` idempotent: safe to re-run without destroying existing user configuration (`apps.json`) or breaking virtual environments.
- Use `%h` (systemd user home specifier) or explicit non-hardcoded paths in unit files; never hardcode a specific developer username.
- Document required OS packages clearly (`playerctl`, `pulseaudio-utils`, `avahi-daemon`).

## Guidelines & Patterns
- Configure `Restart=on-failure` and `RestartSec=3` in the unit file for resilience.
- Run `uvicorn app.main:app --host 0.0.0.0 --port 8000` directly from the project's Python virtual environment (`backend/.venv/bin/uvicorn`).
- Note `avahi-daemon` so phones can connect via `http://<hostname>.local:8000` without chasing DHCP IP changes.
- Verify that the target notebook's desktop power settings allow closing the lid without suspending when plugged into AC power.

## Code Example (Minimal and Atomic)
```ini
[Unit]
Description=Linux TV Remote Control Backend
After=graphical-session.target network-online.target

[Service]
Type=simple
WorkingDirectory=%h/linux-tv-remote/backend
ExecStart=%h/linux-tv-remote/backend/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
```
