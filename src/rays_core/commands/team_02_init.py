"""Team 2 starter command: /init (read-only RAYS.md draft preview)."""

from __future__ import annotations

from pathlib import Path

from .registry import CommandContext, register_command

_SKIP_DIRS = frozenset({".git", ".rays", "node_modules", "__pycache__", "dist", "build", "release"})
_MAX_ENTRIES = 40


def _collect_top_level(root: Path) -> tuple[list[str], list[str]]:
    dirs: list[str] = []
    files: list[str] = []
    try:
        for entry in sorted(root.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
            if entry.name in _SKIP_DIRS:
                continue
            if entry.is_dir():
                dirs.append(f"{entry.name}/")
            else:
                files.append(entry.name)
            if len(dirs) + len(files) >= _MAX_ENTRIES:
                break
    except OSError:
        pass
    return dirs, files


def handle_init(ctx: CommandContext) -> str:
    root = ctx.codebase_root
    if not root.exists():
        return f"Workspace directory not found: {root}"
    dirs, files = _collect_top_level(root)
    existing = (root / "RAYS.md").exists()
    lines = [
        f"Preview only (no file written) — {root.name}",
        f"Existing RAYS.md: {'yes' if existing else 'no'}",
        "",
        "## Draft RAYS.md",
        f"# {root.name}",
        "",
        "### Top-level directories",
        *(f"- {d}" for d in (dirs or ["(none)"])),
        "",
        "### Top-level files",
        *(f"- {f}" for f in (files or ["(none)"])),
        "",
        "Note: writing RAYS.md to disk is intentionally disabled in this Day 1 starter.",
    ]
    return "\n".join(lines)


register_command(
    name="/init",
    handler=handle_init,
    description="Preview a starter RAYS.md draft (read-only)",
    usage="/init",
    team="Team 2",
    has_args=False,
    supports_gui=True,
    title="Project Init Preview (/init)",
)
