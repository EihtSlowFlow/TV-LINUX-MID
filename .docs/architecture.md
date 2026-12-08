# Project Architecture and Constraints

## Target stack
- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic.
- **Frontend:** React, Vite, Tailwind CSS, `lucide-react`, `vite-plugin-pwa`.
- **Target OS:** Desktop Linux (e.g., Linux Mint XFCE, Lubuntu, Kubuntu) running on a notebook connected to a TV via HDMI.
- **OS integration:** `google-chrome` / `chromium` / `brave-browser`, `playerctl`, `pactl` (PipeWire/PulseAudio), `systemctl`, `avahi-daemon`.
- **Persistence:** Flat JSON configuration (`backend/config/apps.json`). No relational database.

## Monorepo structure
- `backend/app/main.py`: FastAPI entrypoint, router registration, and production static file mounting (`frontend/dist/`).
- `backend/app/auth.py`: Optional `TV_REMOTE_PIN` guard (`X-TV-Pin`, constant-time compare, per-IP rate limiting).
- `backend/app/routers/`: HTTP/WebSocket route handlers (`apps.py`, `media.py`, `system.py`, `input.py`).
- `backend/app/services/linux_ctrl.py`: Isolated OS command wrappers (`subprocess`).
- `backend/config/apps.json`: User-editable list of streaming platforms and browser settings.
- `backend/tests/`: Automated `pytest` suite with mocked `subprocess` calls.
- `frontend/src/api/client.js`: Centralized `fetch` client targeting `/api/*`.
- `frontend/src/components/`: Mobile-first remote UI (`AppGrid.jsx`, `SearchBar.jsx`, `MediaControls.jsx`, `PowerBar.jsx`, `TouchpadPanel.jsx`, `MenuDrawer.jsx`, `PinModal.jsx`).
- `deploy/`: `tv-remote.service` (`systemd --user`), `start-session.sh` (XDG autostart session env sync), and `install.sh` (with `--check` diagnostics).

## Runtime modes
- **Development:** Vite dev server runs on `:5173` and proxies `/api/*` and `/ws/*` to FastAPI on `:8000`.
- **Production:** `npm run build` outputs `frontend/dist/`. FastAPI serves both `/api/*` and `/` on `:8000` (single origin, no CORS issues).

## API contract
| Method & Route | Purpose | Underlying OS Action |
|---|---|---|
| `GET /api/health` | Liveness check (public) | Returns `{"status": "ok"}` |
| `GET /api/auth/status` | Check whether `TV_REMOTE_PIN` is enabled (public) | Reads `os.environ["TV_REMOTE_PIN"]` |
| `POST /api/auth/verify` | Validate PIN candidate (`{"pin": "..."}`, rate-limited) | Constant-time `secrets.compare_digest` (`401`/`429`) |
| `GET /api/apps` | List configured platforms, `active_app_id`, and `screen_asleep` | Reads `backend/config/apps.json` (+ `pgrep -f <profile_dir>` when an app is marked active) |
| `POST /api/apps/{app_id}` | Focus active platform if still alive, or switch fullscreen (`?force=true` restarts) | `pgrep -f` + best-effort `xdotool`/`kdotool`, or `pkill -f <profile_dir>` + `Popen([browser, --user-data-dir, --app, --start-fullscreen])` |
| `POST /api/apps/{app_id}/search` | Open allowlisted `search_url` template directly with percent-encoded `query` (`{"query": "..."}`) | `pkill -f <profile_dir>` + `Popen([browser, --user-data-dir, --app=<encoded_search_url>, --start-fullscreen])` |
| `POST /api/media/play-pause` | Toggle playback | `playerctl play-pause` |
| `POST /api/media/next` | Next track/episode | `playerctl next` |
| `POST /api/media/prev` | Previous track/episode | `playerctl previous` |
| `POST /api/media/volume` | Adjust volume (`{"delta": "+5%"}`) | `pactl set-sink-volume @DEFAULT_SINK@ <delta>` |
| `POST /api/media/mute` | Toggle mute | `pactl set-sink-mute @DEFAULT_SINK@ toggle` |
| `GET /api/media/audio-outputs` | List active audio sinks and available inactive HDMI/analog card profiles | `LC_ALL=C pactl get-default-sink`, `list sinks`, `list cards` |
| `POST /api/media/audio-output` | Switch default output against live allowlist and move active streams (`{"id": "..."}`) | `pactl set-default-sink` / `set-card-profile` + `move-sink-input` |
| `POST /api/system/browser` | Launch dedicated TV profile as normal browser window (login, extensions, adblock) | `pkill -f <profile_dir>` + `Popen([browser, --user-data-dir, --no-first-run, --no-default-browser-check, --start-maximized])` |
| `POST /api/system/standby` | Turn display off while keeping API online | Best-effort `playerctl pause` + `pkill -f <profile_dir>` + `kscreen-doctor --dpms off` (Wayland) / `xset dpms force off` (X11) |
| `POST /api/system/wake` | Turn display back on | `kscreen-doctor --dpms on` (Wayland) / `xset dpms force on` + `xset s reset` (X11) |
| `POST /api/system/suspend` | Suspend notebook | `systemctl suspend` |
| `POST /api/system/poweroff` | Power off notebook | `systemctl poweroff` |
| `GET /api/input/status` | Check session type and `xdotool`/`ydotool` availability | `shutil.which` |
| `POST /api/input/click` | Trigger allowlisted mouse click (`left`/`right`/`middle`/`double`) | `xdotool click` (X11) / `ydotool click` (Wayland 1.0+) |
| `POST /api/input/scroll` | Vertical scroll (`dy` in `[-10, 10]`) | `xdotool click 4/5` (X11) / `ydotool mousemove --wheel` (Wayland) |
| `POST /api/input/key` | Press allowlisted navigation/shortcut key | `xdotool key` (X11) / `ydotool key` evdev codes (Wayland) |
| `POST /api/input/type` | Type plain text (max 200 chars, no control chars, optional `submit`) | `xdotool type --` (X11) / `ydotool type --` (Wayland) |
| `WS /ws/touchpad` | Live pointer `move`, `click`, `scroll`, `key`, `type` (same-origin guard; requires initial `{"type":"auth","pin":"..."}` when `TV_REMOTE_PIN` is set) | Dispatched via `asyncio.to_thread` to `xdotool`/`ydotool` |

## Source of truth
1. `backend/requirements.txt`, `frontend/package.json`, and `backend/config/apps.json`.
2. Active source code in `backend/` and `frontend/`.
3. This document, followed by the applicable skills in `.agents/skills/`.

If these sources disagree, report the discrepancy before editing.
