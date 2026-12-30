"""Team 7 starter command: /skill-lock (read-only SKILL.md header scan)."""

from __future__ import annotations

import re
from pathlib import Path

from .registry import CommandContext, register_command

_FRONTMATTER_RE = re.compile(r"^---\s*\n([\s\S]*?)\n---")
_MAX_SKILLS = 50


def _parse_name(skill_md: Path) -> str:
    try:
        text = skill_md.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return skill_md.parent.name
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return skill_md.parent.name
    name_match = re.search(r"^name:\s*[\"']?(.+?)[\"']?\s*$", match.group(1), re.MULTILINE)
    return name_match.group(1).strip() if name_match else skill_md.parent.name


def _scan_dir(root: Path, label: str, found: list[str], seen_dirs: set[Path]) -> None:
    try:
        resolved = root.resolve()
    except OSError:
        return
    if not resolved.is_dir() or resolved in seen_dirs:
        return
    seen_dirs.add(resolved)
    try:
        candidates = sorted(resolved.rglob("SKILL.md"))
    except OSError:
        return
    for skill_md in candidates:
        if len(found) >= _MAX_SKILLS:
            return
        name = _parse_name(skill_md)
        try:
            rel = skill_md.parent.relative_to(resolved)
        except ValueError:
            rel = Path(skill_md.parent.name)
        found.append(f"  - [{label}] {name} ({rel.as_posix()})")


def handle_skill_lock(ctx: CommandContext) -> str:
    found: list[str] = []
    seen_dirs: set[Path] = set()
    roots = [
        (ctx.codebase_root / "skills", "project"),
        (ctx.codebase_root / "src" / "rays_core" / "skills", "bundled"),
        (Path.home() / ".rays" / "skills", "global"),
    ]
    for path, label in roots:
        _scan_dir(path, label, found, seen_dirs)

    lines = [
        f"Discovered SKILL.md headers ({len(found)} shown):",
        *(found or ["  (none found)"]),
        "",
        "Note: lockfile enforcement in skills_orchestrator.py requires a future core change.",
    ]
    return "\n".join(lines)


register_command(
    name="/skill-lock",
    handler=handle_skill_lock,
    description="Scan SKILL.md headers (enforcement pending)",
    usage="/skill-lock",
    team="Team 7",
    has_args=False,
    supports_gui=True,
    title="Skill Lock (/skill-lock)",
)
