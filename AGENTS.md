# AGENTS.md

## Purpose
Assist with a maintainable local-network TV remote control application (**Linux TV Remote**) using **Python 3.11+, FastAPI, React (Vite + Tailwind CSS PWA), and Linux user-level `systemd`**. Always respect the existing repository; `backend/requirements.txt`, `frontend/package.json`, `backend/config/apps.json`, active configuration, and source code are the source of truth for implementation details.

## Global rules
- Inspect the project structure, versions, conventions, local changes, and documentation before editing.
- Do not add frameworks, dependencies, architectural layers, or tools without a demonstrated need (no Redux, no databases, no Docker unless explicitly requested).
- Respect strict layer separation: **Python/FastAPI** lives only in `backend/`, **React/Vite/Tailwind** lives only in `frontend/`, and **Linux service/install scripts** live only in `deploy/`.
- Keep code identifiers and comments in English. See `.agents/skills/code-conventions/SKILL.md` for the shared convention.
- Treat all HTTP/WebSocket input from the LAN as untrusted; validate inputs server-side with Pydantic, enforce allowlists from `apps.json`, and **never** execute shell commands with `shell=True`.
- Never run destructive system commands (`systemctl poweroff`, `systemctl suspend`, `pkill`) directly during automated tests; always mock `subprocess` calls in tests.
- Preserve existing work; do not discard local changes or silently expand scope.
- Keep detailed rules in skills and persistent architecture information in `.docs/`; do not duplicate them here.
- Before ending a session, update the active handoff document in `.docs/exec-plans/` using the project template (`HANDOFF_TEMPLATE.md`). Record only verified facts: status, scope, changes, tests, risks, and next steps.
- When resuming work in a new session or on another machine, read the current handoff and `.context/initial-requirements.md` before editing code.

## Progressive skill disclosure
1. Identify the task type.
2. Load **only** the skills triggered by that task; add another only when a real secondary responsibility is involved.
3. Read the primary skill and open linked references only when needed.
4. If applicable rules conflict, report the conflict before implementation.

| Task | Primary skill | Load additionally when needed |
|---|---|---|
| FastAPI app, routers, Pydantic schemas, static build serving, or `apps.json` | `fastapi-backend` | `lan-security`, `linux-system-control` |
| Browser launch, `playerctl`, `pactl`, `systemctl`, or X11/Wayland input (`xdotool`/`ydotool`) | `linux-system-control` | `lan-security`, `systemd-deployment` |
| Command injection prevention, allowlists, LAN exposure, or PIN/auth guards | `lan-security` | Skill for the affected layer |
| React components, hooks, Vite config, API client (`fetch`/WS), or PWA manifest | `react-vite-pwa` | `tailwind-mobile-ui` |
| Mobile-first dark layout, touch targets, Lucide icons, or confirmation modals | `tailwind-mobile-ui` | `react-vite-pwa` |
| `systemd --user` service, `avahi-daemon`, `install.sh`, or Linux session integration | `systemd-deployment` | `linux-system-control`, `lan-security` |
| Naming, comments, Python/JS style, or cross-layer conventions | `code-conventions` | Skills for the affected technology |
| Pytest suite, `subprocess` mocking, build checks, bug diagnosis, or LAN smoke tests | `qa-regression` | Technical skills for the affected area |

## Workflow
- For explicitly requested, routine, bounded changes, inspect, implement, and verify without asking redundant confirmation questions.
- Before broad architectural changes, adding dependencies, destructive operations, or changing the API contract: explain the impact and wait for approval.
- Run checks already configured in the project (`pytest`, `npm run build`); do not invent lint commands or install tools solely to satisfy a skill.
- At the end, report what changed, which tests ran, and what remains unverified.
- Keep the handoff updated at the end of each work session to maintain continuity across agents and machines.

## Definition of done
The change satisfies the request, respects backend/frontend/Linux boundaries and security rules, avoids unrelated modifications, and reports relevant tests and limitations.
