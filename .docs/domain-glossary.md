# Domain Glossary

Shared vocabulary for **Linux TV Remote** across backend, frontend, and Linux deployment layers.

| Concept | Code identifier | Notes |
|---|---|---|
| Streaming platform / channel button | `AppEntry` / `app_id` | Defined in `backend/config/apps.json` (`id`, `name`, `url`, `color`) |
| Isolated TV browser session | `profile_dir` (`~/.tv-profile`) | Dedicated Chromium/Chrome `--user-data-dir` so sessions persist and old windows can be closed cleanly via `pkill -f` |
| Media playback command | `play-pause`, `next`, `prev` | Routed through MPRIS via `playerctl` |
| Audio volume delta | `delta` (`+5%`, `-5%`) | Bounded string applied to `@DEFAULT_SINK@` via `pactl` |
| Host power action | `suspend`, `poweroff` | Executed via `systemctl`; always protected by a UI confirmation modal |
| Remote client (PWA) | `frontend/` | Mobile-first React app installed to phone home screen via `vite-plugin-pwa` |
| Host server | `backend/` | FastAPI service running under `systemd --user` on port `8000` |
| Local discovery hostname | `<hostname>.local` | Resolved over LAN via `avahi-daemon` (mDNS) |
