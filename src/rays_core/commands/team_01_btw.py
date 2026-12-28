"""Team 1 starter command: /btw (ephemeral side question, never saves history)."""

from __future__ import annotations

from .registry import CommandContext, register_command


def handle_btw(ctx: CommandContext) -> str:
    question = ctx.args.strip()
    if not question:
        return "Usage: /btw <side question>\nAsks a one-off question without saving to conversation history."
    if ctx.ai_client is None:
        return "AI client is not configured; cannot answer /btw right now."
    system_prompt = (
        "Answer the user's side question concisely. "
        "Do not assume changes to files or conversation history."
    )
    try:
        answer = ctx.ai_client.generate_text(question, system_prompt=system_prompt)
    except Exception as exc:
        return f"/btw could not reach the model ({ctx.ai_client.provider}/{ctx.ai_client.model}): {exc}"
    return answer.strip() or "(Empty response from model.)"


register_command(
    name="/btw",
    handler=handle_btw,
    description="Ask a one-off side question without saving history",
    usage="/btw <question>",
    team="Team 1",
    has_args=True,
    supports_gui=True,
    title="Side Question (/btw)",
)
