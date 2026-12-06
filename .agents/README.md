# Skills Harness for Linux TV Remote (FastAPI + React PWA + Linux)

This modular harness structures agent instructions for the **Linux TV Remote** monorepo without mixing languages, frameworks, or operational layers.

## How to use it
1. Keep `AGENTS.md` at the repository root as the global entrypoint.
2. Keep `.agents/skills/*/SKILL.md` for task-scoped rules; load only the skills selected by the matrix in `AGENTS.md`—never concatenate every `SKILL.md` into one prompt.
3. Keep `.docs/` for persistent architectural truth, domain vocabulary, and session handoffs (`.docs/exec-plans/`).
4. Keep `.context/` for raw project briefs, requirements, and session notes.

## Contents
- `AGENTS.md`: concise global index, boundaries, and skill-activation matrix.
- `.docs/architecture.md`: source of truth for the stack, directory layout, and API contract.
- `.docs/domain-glossary.md`: shared vocabulary between backend, frontend, and Linux control layer.
- `.docs/exec-plans/HANDOFF_TEMPLATE.md`: session continuity and traceability template.
- `.context/initial-requirements.md`: baseline project goals and constraints.
- `.agents/skills/*/SKILL.md`: 8 focused skills, each with an activation description, mandatory rules, guidelines, and an atomic example.

## Skill Index
| Skill | Scope |
|---|---|
| `fastapi-backend` | Python 3.11+, FastAPI routers, Pydantic validation, `apps.json`, serving `frontend/dist` |
| `linux-system-control` | `subprocess` wrappers for Chrome/Chromium, `playerctl`, `pactl`, `systemctl`, `xdotool`/`ydotool` |
| `lan-security` | `shell=False`, allowlists, safe error handling, non-root execution, LAN threat model |
| `react-vite-pwa` | React hooks/components, Vite dev proxy, `vite-plugin-pwa`, centralized `fetch` client |
| `tailwind-mobile-ui` | Mobile-first dark theme, large touch targets, `lucide-react`, confirmation modals |
| `systemd-deployment` | `systemd --user` service, `graphical-session.target`, `avahi-daemon` (`.local`), `install.sh` |
| `code-conventions` | English identifiers/comments, PEP 8 vs ES6+/React naming, clean boundaries |
| `qa-regression` | `pytest` with mocked `subprocess`, `npm run build`, LAN/mobile verification |

## Design principle
`AGENTS.md` answers **what to load**; each `SKILL.md` answers **how to act on that task**; `.docs/` holds project facts that should not be repeated in every instruction. A skill may reference another skill, but must not duplicate it.
