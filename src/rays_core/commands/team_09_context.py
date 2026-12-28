"""Team 9 starter command: /context (read-only workspace/model/rules summary)."""

from __future__ import annotations

from .registry import CommandContext, register_command


def _find_rule_files(ctx: CommandContext) -> list[str]:
    root = ctx.codebase_root
    found: list[str] = []
    for single in ("RAYS.md", "AGENTS.md", "CLAUDE.md"):
        if (root / single).is_file():
            found.append(single)
    for rel_dir in (".rays/rules", ".agents/rules"):
        rule_dir = root / rel_dir
        if rule_dir.is_dir():
            try:
                for path in sorted(rule_dir.glob("*.md")):
                    if path.is_file():
                        found.append(f"{rel_dir}/{path.name}")
            except OSError:
                continue
    return found


def handle_context(ctx: CommandContext) -> str:
    llm_cfg = ctx.config.get("llm", {}) if hasattr(ctx.config, "get") else {}
    provider = ctx.ai_client.provider if ctx.ai_client else str(llm_cfg.get("provider", "unknown"))
    model = ctx.ai_client.model if ctx.ai_client else str(llm_cfg.get("model", "unknown"))
    rules = _find_rule_files(ctx)
    lines = [
        f"Workspace: {ctx.codebase_root}",
        f"Surface:   {ctx.surface}",
        f"Provider:  {provider or 'unknown'}",
        f"Model:     {model or 'unknown'}",
        "",
        "Rule / instruction files:",
        *(f"  - {item}" for item in (rules or ["(none found)"])),
        "",
        "Note: lossless /compact requires a future change in chat_context_pipeline.py.",
    ]
    return "\n".join(lines)


register_command(
    name="/context",
    handler=handle_context,
    description="Show workspace, model, and rule files summary",
    usage="/context",
    team="Team 9",
    has_args=False,
    supports_gui=True,
    title="Context Summary (/context)",
)
