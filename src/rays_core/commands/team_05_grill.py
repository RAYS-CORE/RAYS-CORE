"""Team 5 starter command: /grill-me (clarifying questions preview)."""

from __future__ import annotations

from .registry import CommandContext, register_command


def handle_grill_me(ctx: CommandContext) -> str:
    topic = ctx.args.strip() or "this task"
    lines = [
        f"Clarifying questions for: {topic}",
        "",
        "1. What is the exact expected output or user-visible behavior?",
        "2. Which files, modules, or interfaces must remain untouched?",
        "3. What edge cases or failure modes matter most?",
        "4. How should we verify success (unit test, CLI check, or UI check)?",
        "5. Are there any backwards-compatibility or security constraints?",
        "",
        "Note: interactive pre-plan pause requires a future core change.",
    ]
    return "\n".join(lines)


register_command(
    name="/grill-me",
    handler=handle_grill_me,
    description="List clarifying questions before planning",
    usage="/grill-me [topic]",
    team="Team 5",
    has_args=True,
    supports_gui=True,
    title="Clarify Plan (/grill-me)",
)
