---
name: tailwind-mobile-ui
description: Use this skill when designing or modifying the mobile-first remote control layout, dark theme styling, touch targets, Lucide icons, or confirmation modals in frontend/.
---
# Name: Tailwind Mobile-First Remote UI

## Description
Use this skill for visual layout, ergonomics, and accessibility of the phone remote control interface built with Tailwind CSS and `lucide-react`.

## Universal Rules (Mandatory)
- Design mobile-first for one-handed portrait operation (`360px–430px` viewport width) with a dark background (e.g., `bg-slate-950`) to avoid glare in a dark room.
- Keep primary interactive buttons large and easy to tap (`min-h-16` or `h-16`+, generous spacing) with clear active/pressed visual feedback (`active:scale-95`).
- Protect destructive system controls (`Suspend`, `Power Off`) behind a confirmation modal so accidental thumb taps cannot shut down the notebook.
- Use `lucide-react` for all control icons; do not add extra icon packs or raw inline SVG blobs unless unavoidable.
- Include accessible labels (`aria-label`) on icon-only buttons (volume, mute, play/pause, power).

## Guidelines & Patterns
- Trigger subtle haptic feedback on supported mobile browsers (`navigator.vibrate?.(25)`) when a command succeeds.
- Render platform cards in a 2-column grid (`grid-cols-2 gap-3`) using each app's accent color from `apps.json` cleanly (e.g., subtle border or badge) while preserving readable text contrast.
- Keep the connection status indicator (online/offline dot + text) always visible in the top bar.
- Avoid custom CSS files when standard Tailwind utility classes express the layout cleanly.

## Code Example (Minimal and Atomic)
```jsx
import { Volume2 } from 'lucide-react';

export function VolumeUpButton({ onPress, disabled }) {
    return (
        <button
            type="button"
            aria-label="Increase volume"
            disabled={disabled}
            onClick={onPress}
            className="flex min-h-16 items-center justify-center rounded-2xl bg-slate-800 text-slate-100 active:scale-95 disabled:opacity-50"
        >
            <Volume2 className="h-6 w-6" />
        </button>
    );
}
```
