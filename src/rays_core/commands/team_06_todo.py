"""Team 6 starter command: /todo (read-only checklist view)."""

from __future__ import annotations

import re

from .registry import CommandContext, register_command

_CHECKLIST_RE = re.compile(r"^\s*[-*]\s+\[[ xX]\]\s+.+$")


def handle_todo(ctx: CommandContext) -> str:
    note = "Note: live mid-run prompt combining in agent_orchestrator.py requires a future core change."
    if ctx.args.strip():
        return "\n".join(
            [
                "Checklist preview (not persisted):",
                f"  - [ ] {ctx.args.strip()}",
                "",
                note,
            ]
        )

    todo_file = ctx.codebase_root / "TODO.md"
    if todo_file.is_file():
        try:
            items = [
                line.strip()
                for line in todo_file.read_text(encoding="utf-8", errors="ignore").splitlines()
                if _CHECKLIST_RE.match(line)
            ]
        except OSError:
            items = []
        if items:
            return "\n".join(["Checklist items from TODO.md:", *(f"  {item}" for item in items[:30]), "", note])

    return "\n".join(
        [
            "No active TODO.md checklist items found.",
            "Usage: /todo [item text]",
            "",
            note,
        ]
    )


register_command(
    name="/todo",
    handler=handle_todo,
    description="View checklist status (live queue pending)",
    usage="/todo [item]",
    team="Team 6",
    has_args=True,
    supports_gui=True,
    title="Todo Checklist (/todo)",
)
