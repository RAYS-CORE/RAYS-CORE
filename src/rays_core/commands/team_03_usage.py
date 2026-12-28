"""Team 3 starter command: /usage (read-only active model/provider summary)."""

from __future__ import annotations

from .registry import CommandContext, register_command


def handle_usage(ctx: CommandContext) -> str:
    llm_cfg = ctx.config.get("llm", {}) if hasattr(ctx.config, "get") else {}
    provider = ctx.ai_client.provider if ctx.ai_client else str(llm_cfg.get("provider", "unknown"))
    model = ctx.ai_client.model if ctx.ai_client else str(llm_cfg.get("model", "unknown"))
    num_ctx = ctx.ai_client.num_ctx if ctx.ai_client else int(llm_cfg.get("num_ctx", 0) or 0)
    lines = [
        f"Provider: {provider or 'unknown'}",
        f"Model:    {model or 'unknown'}",
        f"Context:  {num_ctx if num_ctx else 'default'} tokens",
        "",
        "Live per-session token counters require a future core change (ai_client.py + StatusBar.tsx).",
    ]
    return "\n".join(lines)


register_command(
    name="/usage",
    handler=handle_usage,
    description="Show active provider/model info (token counter pending)",
    usage="/usage",
    team="Team 3",
    has_args=False,
    supports_gui=True,
    title="Usage (/usage)",
)
