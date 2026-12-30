"""Team 4 starter command: /commit (preview-only git status + secret scan; no --apply)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .registry import CommandContext, register_command

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Private key header", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)
_MAX_SCAN_BYTES = 200_000
_MAX_FILES_SCANNED = 50


def _scan_files_for_secrets(root: Path, rel_paths: list[str]) -> list[str]:
    hits: list[str] = []
    for rel in rel_paths[:_MAX_FILES_SCANNED]:
        candidate = (root / rel).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError:
            continue
        if not candidate.is_file():
            continue
        try:
            if candidate.stat().st_size > _MAX_SCAN_BYTES:
                continue
            text = candidate.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for label, pattern in _SECRET_PATTERNS:
            if pattern.search(text):
                hits.append(f"{rel}: potential {label} (redacted)")
    return hits


def handle_commit(ctx: CommandContext) -> str:
    notes: list[str] = []
    if "--apply" in ctx.args.split():
        notes.append("Notice: /commit is preview-only on Day 1; --apply is disabled.")
        notes.append("")

    root = ctx.codebase_root
    try:
        proc = subprocess.run(
            ["git", "status", "--short"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return "\n".join([*notes, f"Unable to run git status: {exc}"])

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        return "\n".join([*notes, f"Git status unavailable: {err}"])

    status_lines = [line for line in proc.stdout.splitlines() if line.strip()]
    if not status_lines:
        return "\n".join([*notes, "Working tree is clean (preview only — nothing staged or committed)."])

    changed_paths = [line[3:].strip().split(" -> ")[-1].strip('"') for line in status_lines if len(line) > 3]
    secret_hits = _scan_files_for_secrets(root, changed_paths)

    lines = [
        *notes,
        "Commit Preview (read-only — no files staged or committed):",
        "",
        "Changed files:",
        *(f"  {line}" for line in status_lines[:40]),
    ]
    if len(status_lines) > 40:
        lines.append(f"  ... ({len(status_lines) - 40} more)")
    lines.append("")
    if secret_hits:
        lines.append("Secret scan warnings:")
        lines.extend(f"  [!] {hit}" for hit in secret_hits)
    else:
        lines.append("Secret scan: no obvious secret patterns found in changed files.")
    return "\n".join(lines)


register_command(
    name="/commit",
    handler=handle_commit,
    description="Preview git status and scan for secrets (read-only)",
    usage="/commit",
    team="Team 4",
    has_args=False,
    supports_gui=True,
    title="Commit Preview (/commit)",
)
