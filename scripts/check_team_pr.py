#!/usr/bin/env python3
"""Static PR guard for contributor team slash-command PRs.

Never imports or executes PR code — inspects file paths and AST only.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

TEAM_CMD_RE = re.compile(r"^src/rays_core/commands/team_(\d{2})_[a-z0-9_]+\.py$")
TEAM_TEST_RE = re.compile(r"^tests/commands/test_team_(\d{2})\.py$")
DEPENDENCY_MANIFESTS = frozenset(
    {
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "requirements.txt",
        "requirements-dev.txt",
        "package.json",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "Electron_app/RAYS-Studio/ui/package.json",
        "Electron_app/RAYS-Studio/ui/package-lock.json",
        "Electron_app/RAYS-Studio/desktop/package.json",
        "Electron_app/RAYS-Studio/desktop/package-lock.json",
        "Electron_app/RAYS-Studio/pyproject.toml",
    }
)


def _match_allowed_path(path: str) -> tuple[bool, str | None]:
    normalized = path.replace("\\", "/").strip("/")
    if not normalized or ".." in normalized.split("/"):
        return False, None
    cmd_match = TEAM_CMD_RE.match(normalized)
    if cmd_match:
        return True, cmd_match.group(1)
    test_match = TEAM_TEST_RE.match(normalized)
    if test_match:
        return True, test_match.group(1)
    return False, None


def _find_input_calls(tree: ast.AST) -> list[int]:
    lines: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id == "input":
            lines.append(getattr(node, "lineno", 0))
        elif (
            isinstance(func, ast.Attribute)
            and func.attr == "input"
            and isinstance(func.value, ast.Name)
            and func.value.id in {"builtins", "__builtins__"}
        ):
            lines.append(getattr(node, "lineno", 0))
    return sorted(lines)


def check_pr_payload(payload: dict[str, Any]) -> list[str]:
    """Validate a PR JSON payload containing `files` (list of dicts) and optional `contents` (path->str)."""
    errors: list[str] = []
    files = payload.get("files")
    if not isinstance(files, list) or not files:
        return ["PR file list is empty or invalid."]

    contents = payload.get("contents") or {}
    if not isinstance(contents, dict):
        return ["PR contents map is invalid."]

    team_ids: set[str] = set()
    seen_paths: list[tuple[str, str]] = []

    for entry in files:
        if not isinstance(entry, dict):
            errors.append("Invalid file entry in PR payload.")
            continue
        filename = str(entry.get("filename") or "")
        status = str(entry.get("status") or "")
        previous = entry.get("previous_filename")

        paths_to_check = [filename]
        if previous:
            paths_to_check.append(str(previous))

        for path in paths_to_check:
            normalized = path.replace("\\", "/").strip("/")
            if normalized in DEPENDENCY_MANIFESTS or re.match(r".*requirements.*\.txt$", normalized):
                errors.append(f"Contributor PRs may not modify dependency manifest: {path}")
                continue
            allowed, team_id = _match_allowed_path(path)
            if not allowed or team_id is None:
                errors.append(
                    f"Disallowed file path '{path}'. Contributor PRs may only modify "
                    "src/rays_core/commands/team_XX_*.py and tests/commands/test_team_XX.py."
                )
                continue
            team_ids.add(team_id)

        if status != "removed":
            seen_paths.append((filename, status))

    if len(team_ids) > 1:
        sorted_ids = ", ".join(sorted(team_ids))
        errors.append(f"PR mixes multiple team IDs ({sorted_ids}). Keep one team per PR.")

    for filename, _status in seen_paths:
        if not filename.endswith(".py"):
            continue
        source = contents.get(filename)
        if source is None:
            errors.append(f"Missing file content for static check: {filename}")
            continue
        if not isinstance(source, str):
            errors.append(f"Invalid file content type for static check: {filename}")
            continue
        try:
            tree = ast.parse(source, filename=filename)
        except SyntaxError as exc:
            errors.append(f"Syntax error in {filename} (line {exc.lineno}): {exc.msg}")
            continue
        input_lines = _find_input_calls(tree)
        if input_lines:
            joined = ", ".join(str(line) for line in input_lines)
            errors.append(
                f"Blocking input() / builtins.input() call detected in {filename} at line(s): {joined}"
            )

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Statically check contributor team PRs.")
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Path to JSON file containing {files: [...], contents: {path: text}}.",
    )
    args = parser.parse_args(argv)
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    errors = check_pr_payload(payload)
    if errors:
        print("Team PR Guard FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print("Team PR Guard PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
