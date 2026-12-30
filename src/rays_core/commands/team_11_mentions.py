"""Team 11 starter command: /mentions (read-only rule files listing for @ mentions)."""

from __future__ import annotations

from .registry import CommandContext, register_command


def handle_mentions(ctx: CommandContext) -> str:
    root = ctx.codebase_root
    entries: list[str] = []
    for rel_dir in (".rays/rules", ".agents/rules"):
        rule_dir = root / rel_dir
        if not rule_dir.is_dir():
            continue
        try:
            for path in sorted(rule_dir.glob("*.md")):
                if path.is_file():
                    entries.append(f"  @{rel_dir}/{path.name}")
        except OSError:
            continue

    lines = [
        "Rule files discovered for @ mentions:",
        *(entries or ["  (none found under .rays/rules/*.md or .agents/rules/*.md)"]),
        "",
        "Note: interactive @ autocomplete requires a future core UI change.",
    ]
    return "\n".join(lines)


register_command(
    name="/mentions",
    handler=handle_mentions,
    description="List .rays/rules and .agents/rules files for @ mentions",
    usage="/mentions",
    team="Team 11",
    has_args=False,
    supports_gui=True,
    title="Mentions (/mentions)",
)
