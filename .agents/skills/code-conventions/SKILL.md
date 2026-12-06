---
name: code-conventions
description: Use this skill when establishing or refactoring naming rules, comments, formatting, file organization, or cross-language conventions in this repository.
---
# Name: Code Conventions

## Description
Use this skill when code style or naming consistency is the task, or when a substantive refactor adds declarations that must match repository conventions.

## Universal Rules (Mandatory)
- Inspect nearby files and existing tooling before applying or changing conventions.
- Write all code identifiers (modules, classes, functions, variables, routes, JSON keys, and component names) consistently in English.
- Write code comments and test-intent comments in English; keep them concise and focused on intent or non-obvious decisions.
- Follow each language's idiomatic naming: Python uses `snake_case` for functions/variables/files and `PascalCase` for classes; React/JS uses `camelCase` for functions/variables and `PascalCase` for component files and names.
- Do not narrate straightforward lines of code or run formatters across unrelated files.

## Guidelines & Patterns
- Keep `backend/` strictly Python/JSON and `frontend/` strictly React/JS/Tailwind; do not mix build artifacts into version control (`.gitignore` must exclude `.venv/`, `node_modules/`, `frontend/dist/`).
- Use type hints in Python function signatures and Pydantic models for API contracts.
- Keep domain vocabulary in `.docs/domain-glossary.md`; do not duplicate glossary tables inside general skills.
- If a naming rule conflicts with an existing API contract or public file path, report the conflict before renaming.

## Code Example (Minimal and Atomic)
```python
# Clamp volume step to prevent accidental max-volume jumps
def normalize_volume_step(step_percent: int) -> str:
    clamped = max(-20, min(20, step_percent))
    sign = "+" if clamped >= 0 else ""
    return f"{sign}{clamped}%"
```
