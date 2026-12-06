# Initial Project Brief — Linux TV Remote

## Goal
Turn a spare Linux notebook connected via HDMI to a Smart TV into a living-room media center controlled from any smartphone on the same Wi-Fi network, replicating the feel of a traditional TV remote with dedicated platform buttons (Netflix, YouTube, Crunchyroll, Spotify).

## Core Constraints & Decisions
- **OS on target notebook:** Lightweight desktop Linux (not a closed Kodi-only OS like LibreELEC) so Widevine DRM and web platforms (Netflix, Crunchyroll, YouTube, Spotify) work reliably in a standard browser.
- **Browser behavior:** Pressing a platform button on the phone closes the previous TV browser window cleanly (`pkill -f` on a dedicated `~/.tv-profile`) and opens the new platform in `--app` + `--start-fullscreen` mode so tabs/bars are hidden and sessions stay logged in.
- **Client approach:** React + Vite + Tailwind CSS configured as a **PWA** (`vite-plugin-pwa`) so any phone on the LAN can add it to the home screen without compiling APKs.
- **Backend approach:** Python + FastAPI + Uvicorn serving `/api/*` and the compiled `frontend/dist/` on a single port (`8000`).
- **Auto-start:** User-level `systemd --user` service (`tv-remote.service`) so it inherits the desktop graphical session (`DISPLAY`/`WAYLAND_DISPLAY`) and user audio socket (PipeWire/PulseAudio).
- **Local discovery:** `avahi-daemon` (mDNS) to reach the notebook via `http://<hostname>.local:8000`.

## Planned Phases
1. **Phase 1 — Backend MVP:** `apps.json`, `linux_ctrl.py`, FastAPI routers, and `pytest` suite with mocked `subprocess`.
2. **Phase 2 — Frontend MVP:** Vite + React + Tailwind + `vite-plugin-pwa`, dev proxy, `AppGrid`, `MediaControls`, `PowerBar` with power confirmation modal.
3. **Phase 3 — Integration & Deployment:** Mount `frontend/dist` in FastAPI, `deploy/tv-remote.service`, `deploy/install.sh`, and LAN smoke test from smartphone.
4. **Phase 4 — v2 Enhancements (Out of MVP scope):** Live touchpad/keyboard via WebSockets (`/ws/touchpad`) using `xdotool` (X11) or `ydotool` (Wayland), live volume readout, optional LAN PIN.
