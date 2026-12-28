"""Team 8 starter command: /output-style (read-only preset preview)."""

from __future__ import annotations

from .registry import CommandContext, register_command

_PRESETS: dict[str, str] = {
    "concise": "Short, direct answers with minimal commentary and compact code snippets.",
    "default": "Balanced explanations, clear structure, and actionable verification steps.",
    "learning": "Step-by-step walkthroughs explaining trade-offs and design rationale.",
}


def handle_output_style(ctx: CommandContext) -> str:
    requested = ctx.args.strip().lower()
    note = "Note: persisting output style without config mutation requires a future core change."
    if requested:
        desc = _PRESETS.get(requested)
        if desc is None:
            valid = ", ".join(sorted(_PRESETS))
            return f"Unknown preset '{requested}'. Available presets: {valid}\n\n{note}"
        return f"Preview — {requested}: {desc}\n\n{note}"

    lines = ["Output style presets (preview only — config unchanged):", ""]
    for name, desc in _PRESETS.items():
        lines.append(f"  {name:<10} {desc}")
    lines.extend(["", note])
    return "\n".join(lines)


register_command(
    name="/output-style",
    handler=handle_output_style,
    description="Preview concise/default/learning output presets",
    usage="/output-style [preset]",
    team="Team 8",
    has_args=True,
    supports_gui=True,
    title="Output Style (/output-style)",
)
