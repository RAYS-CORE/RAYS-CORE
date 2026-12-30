"""Team 10 starter command: /theme (CLI-only palette presets preview)."""

from __future__ import annotations

from .registry import CommandContext, register_command

_THEMES: dict[str, str] = {
    "violet": "Default RAYS lavender/violet CLI accents.",
    "midnight": "Cool slate/indigo dark terminal palette.",
    "rose": "High-contrast pink/magenta accents.",
    "mono": "Minimal grayscale palette for plain terminals.",
}


def handle_theme(ctx: CommandContext) -> str:
    requested = ctx.args.strip().lower()
    note = "Note: live theme switching awaits future rays_ui.py / SettingsModal.tsx support (CLI only on Day 1)."
    if requested:
        desc = _THEMES.get(requested)
        if desc is None:
            valid = ", ".join(sorted(_THEMES))
            return f"Unknown theme '{requested}'. Available CLI palettes: {valid}\n\n{note}"
        return f"Preview — {requested}: {desc}\n\n{note}"

    lines = ["CLI palette presets (read-only preview):", ""]
    for name, desc in _THEMES.items():
        lines.append(f"  {name:<10} {desc}")
    lines.extend(["", note])
    return "\n".join(lines)


register_command(
    name="/theme",
    handler=handle_theme,
    description="List CLI palette presets (CLI only)",
    usage="/theme [preset]",
    team="Team 10",
    has_args=True,
    supports_gui=False,
    title="CLI Themes (/theme)",
)
