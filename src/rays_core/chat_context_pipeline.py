"""
Chat-mode context pipeline.

This pipeline is intentionally read-only and bypasses editing execution. It:
1) Selects relevant files from batched skeletons.
2) Retrieves symbol chunks using the existing symbol-detection pipeline.
3) Answers the user with full file contents + symbol chunks context.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from . import rays_ui
from .ai_client import AIClient
from .file_skeleton import FileSkeletonGenerator
from .symbol_detection import SymbolDetector

DEFAULT_RULE_MAX_LINES = 200
_SKIP_DIRS = frozenset(
    {".git", ".rays", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "release", ".pytest_cache"}
)
_FOLDER_NOTES = {
    "src": "Main source code",
    "tests": "Automated test suite",
    "docs": "Project documentation",
    "scripts": "Helper and build scripts",
    "examples": "Example configs and usage",
    ".github": "GitHub Actions workflows and templates",
    "Electron_app": "Desktop GUI app (Electron)",
}


def load_rule_file(codebase_root: Path, max_lines: int = DEFAULT_RULE_MAX_LINES) -> Tuple[str, str]:
    """Load RAYS.md, falling back to AGENTS.md, capped to max_lines."""
    for filename in ("RAYS.md", "AGENTS.md"):
        candidate = codebase_root / filename
        if not candidate.is_file():
            continue
        try:
            text = candidate.read_text(encoding="utf-8", errors="ignore").strip()
        except OSError:
            continue
        if not text:
            continue
        lines = text.splitlines()
        if len(lines) > max_lines:
            lines = lines[: max_lines - 1] + [f"... (truncated to {max_lines} lines)"]
        return filename, "\n".join(lines)
    return "", ""


def format_rule_context(codebase_root: Path, max_lines: int = DEFAULT_RULE_MAX_LINES) -> Tuple[str, str]:
    """Return (filename, formatted_block) for injecting project rules into prompts."""
    name, content = load_rule_file(codebase_root, max_lines=max_lines)
    if not content:
        return "", ""
    block = f"PROJECT RULES ({name}):\n{content}\n\n"
    return name, block


def _extract_repo_commands(root: Path) -> List[str]:
    """Extract verified build/test/dev commands from repo manifest files."""
    commands: List[str] = []
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        text = pyproject.read_text(encoding="utf-8", errors="ignore")
        if "[project.optional-dependencies]" in text and "dev" in text:
            commands.append('python -m pip install -e ".[dev]"')
        if "pytest" in text:
            commands.append("python -m pytest tests/ -q")
    pkg_json = root / "package.json"
    if pkg_json.is_file():
        try:
            scripts = json.loads(pkg_json.read_text(encoding="utf-8", errors="ignore")).get("scripts", {})
            for name in list(scripts.keys())[:10]:
                commands.append(f"npm run {name}")
        except (ValueError, OSError):
            pass
    makefile = root / "Makefile"
    if makefile.is_file():
        text = makefile.read_text(encoding="utf-8", errors="ignore")
        targets = re.findall(r"^([a-zA-Z][a-zA-Z0-9_-]*)\s*:", text, re.MULTILINE)
        for target in targets[:8]:
            commands.append(f"make {target}")
    if (root / "Cargo.toml").is_file():
        commands.extend(["cargo build", "cargo test"])
    if (root / "go.mod").is_file():
        commands.extend(["go build ./...", "go test ./..."])
    return list(dict.fromkeys(commands))


def build_rays_md(codebase_root: Path, max_lines: int = DEFAULT_RULE_MAX_LINES) -> str:
    """Scan a repository and generate a concise RAYS.md rule file (< max_lines)."""
    dirs: List[str] = []
    files: List[str] = []
    if codebase_root.is_dir():
        for entry in sorted(codebase_root.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
            if entry.name in _SKIP_DIRS:
                continue
            if entry.is_dir():
                dirs.append(entry.name)
            else:
                files.append(entry.name)

    commands = _extract_repo_commands(codebase_root)
    existing_docs = [
        f for f in ("README.md", "CONTRIBUTING.md", "AGENTS.md", "CLAUDE.md", ".cursorrules") if (codebase_root / f).is_file()
    ]
    workflows_dir = codebase_root / ".github" / "workflows"
    workflows = sorted(p.name for p in workflows_dir.glob("*.y*ml")) if workflows_dir.is_dir() else []

    lines = [
        f"# {codebase_root.resolve().name} — RAYS Project Guide",
        "",
        "Short project rules loaded automatically by RAYS at chat and planning start.",
        "Keep this file under 200 lines. Edit freely with repo-specific conventions.",
        "",
        "## Build & Test Commands",
        *([f"- `{cmd}`" for cmd in commands] if commands else ["- (No standard manifest commands detected)"]),
        "",
        "## Folder Notes",
    ]
    if dirs:
        for d in dirs[:25]:
            note = _FOLDER_NOTES.get(d)
            lines.append(f"- `{d}/` — {note}" if note else f"- `{d}/`")
    else:
        lines.append("- (No top-level subdirectories)")

    if files:
        lines.extend(["", "## Key Root Files", *[f"- `{f}`" for f in files[:20]]])
    if existing_docs:
        lines.extend(["", "## Existing Docs & Rule Files", *[f"- `{doc}`" for doc in existing_docs]])
    if workflows:
        lines.extend(["", "## CI Workflows", *[f"- `.github/workflows/{wf}`" for wf in workflows[:10]]])

    if len(lines) > max_lines:
        lines = lines[: max_lines - 1] + [f"... (truncated to {max_lines} lines)"]
    return "\n".join(lines) + "\n"


def write_rays_md(
    codebase_root: Path, force: bool = False, max_lines: int = DEFAULT_RULE_MAX_LINES
) -> Dict[str, Any]:
    """Generate and write RAYS.md unless it already exists (use force=True to overwrite)."""
    target = codebase_root / "RAYS.md"
    existing_agents_md = (codebase_root / "AGENTS.md").is_file()
    if target.exists() and not force:
        existing_lines = len(target.read_text(encoding="utf-8", errors="ignore").splitlines())
        return {
            "path": target,
            "created": False,
            "updated": False,
            "line_count": existing_lines,
            "existing_agents_md": existing_agents_md,
        }
    content = build_rays_md(codebase_root, max_lines=max_lines)
    existed = target.exists()
    target.write_text(content, encoding="utf-8")
    return {
        "path": target,
        "created": not existed,
        "updated": existed,
        "line_count": len(content.splitlines()),
        "existing_agents_md": existing_agents_md,
    }


class ChatContextPipeline:
    """Read-only chat responder powered by file and symbol context."""

    def __init__(
        self,
        codebase_root: Path,
        rays_dir: Path,
        ai_client: AIClient,
        symbol_detector: SymbolDetector,
        config: Dict[str, Any],
    ):
        self.codebase_root = codebase_root
        self.rays_dir = rays_dir
        self.ai_client = ai_client
        self.symbol_detector = symbol_detector
        self.config = config
        self.skeleton_generator = FileSkeletonGenerator(codebase_root, rays_dir)

    def _select_relevant_files_from_skeletons(
        self, augmented_prompt: str, analysis: Dict[str, Any]
    ) -> List[str]:
        prompts = self.config.get("chat_mode_prompts", {})
        prompt_template = prompts.get("select_files_from_skeleton_batches", "")
        if not prompt_template:
            return []

        system_prompt = self.config.get("task_analysis_prompts", {}).get("system_instructions")
        batch_size = int(prompts.get("skeleton_batch_size", 150))

        all_files = self.symbol_detector._get_all_codebase_files()
        if not all_files:
            return []

        selected: List[str] = []
        selected_set = set()
        all_files_set = set(all_files)

        rays_ui.print_sub_phase("Chat mode: selecting relevant files")
        for i in range(0, len(all_files), max(1, batch_size)):
            batch = all_files[i : i + batch_size]
            batch_num = i // max(1, batch_size) + 1

            skeleton_text = ""
            for fp in batch:
                skeleton_text += f"\n{'=' * 60}\n"
                skeleton_text += f"FILE: {fp}\n"
                skeleton_text += f"{'=' * 60}\n"
                skeleton_text += self.skeleton_generator.get_file_skeleton(fp, include_docstrings=True)
                skeleton_text += "\n"

            prompt = prompt_template.format(
                user_prompt=augmented_prompt,
                task_type=analysis.get("task_type", "unknown"),
                keywords=", ".join(analysis.get("keywords", [])),
                num_files=len(batch),
                file_skeletons=skeleton_text,
            )

            try:
                rays_ui.log_model_interaction(
                    "Chat skeleton selection",
                    f"batch {batch_num} ({len(batch)} files)",
                )
                result = self.ai_client.generate_json(prompt, system_prompt)
                batch_files = (
                    result.get("relevant_files")
                    or result.get("files")
                    or result.get("selected_files")
                    or []
                )
                for file_path in batch_files:
                    if file_path in all_files_set and file_path not in selected_set:
                        selected_set.add(file_path)
                        selected.append(file_path)
            except Exception as e:
                rays_ui.log_model_interaction("Chat skeleton selection error", str(e)[:120])
                continue

        return selected

    def _load_file_contents(self, files: List[str]) -> List[Dict[str, str]]:
        loaded: List[Dict[str, str]] = []
        for rel_path in files:
            full_path = self.codebase_root / rel_path
            try:
                with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                    loaded.append({"file_path": rel_path, "content": f.read()})
            except Exception:
                continue
        return loaded

    @staticmethod
    def _format_file_context(files_with_content: List[Dict[str, str]]) -> str:
        out = []
        for idx, f in enumerate(files_with_content, 1):
            out.append(f"\n--- FILE {idx} ---")
            out.append(f"PATH: {f['file_path']}")
            out.append("CONTENT:")
            out.append(f["content"])
        return "\n".join(out)

    @staticmethod
    def _format_symbol_context(symbols_with_code: List[Dict[str, Any]]) -> str:
        out = []
        for idx, s in enumerate(symbols_with_code, 1):
            out.append(f"\n--- SYMBOL CHUNK {idx} ---")
            out.append(f"Name: {s.get('symbol_name', 'unknown')}")
            out.append(f"Type: {s.get('symbol_type', 'unknown')}")
            out.append(f"File: {s.get('file_path', '')}")
            out.append(f"Lines: {s.get('start_line', 0)}-{s.get('end_line', 0)}")
            out.append(f"Chunk ID: {s.get('chunk_id', '')}")
            out.append("Code:")
            out.append(s.get("code", ""))
        return "\n".join(out)

    def respond(
        self,
        user_prompt: str,
        augmented_prompt: str,
        analysis: Dict[str, Any],
        memory_symbols: List[Dict[str, Any]],
        memory_context_text: str,
    ) -> Dict[str, Any]:
        """
        Execute read-only /chat flow and return final answer + context stats.
        """
        selected_files = self._select_relevant_files_from_skeletons(augmented_prompt, analysis)
        files_with_content = self._load_file_contents(selected_files)

        symbol_detection = self.symbol_detector.detect_affected_symbols(
            augmented_prompt, analysis, memory_symbols
        )
        final_selection = self.symbol_detector.finalize_symbol_selection(
            augmented_prompt, analysis, symbol_detection, memory_context_text
        )
        symbols_with_code = self.symbol_detector.retrieve_code_chunks(
            final_selection.get("affected_symbols", [])
        )

        prompts = self.config.get("chat_mode_prompts", {})
        answer_template = prompts.get("answer_with_files_and_symbols", "")
        system_prompt = self.config.get("task_analysis_prompts", {}).get("system_instructions")

        if not answer_template:
            return {
                "answer": "Chat mode prompt not configured.",
                "selected_files": selected_files,
                "symbols_with_code": symbols_with_code,
            }

        prompt = answer_template.format(
            user_prompt=user_prompt,
            augmented_prompt=augmented_prompt,
            task_type=analysis.get("task_type", "unknown"),
            keywords=", ".join(analysis.get("keywords", [])),
            num_files=len(files_with_content),
            selected_files=", ".join(selected_files) if selected_files else "None",
            files_content=self._format_file_context(files_with_content),
            num_symbols=len(symbols_with_code),
            symbols_with_code=self._format_symbol_context(symbols_with_code),
        )
        rule_name, rule_context = format_rule_context(self.codebase_root)
        if rule_context:
            prompt = f"{rule_context}{prompt}"

        answer = self.ai_client.generate_text(prompt, system_prompt).strip()
        return {
            "answer": answer or "No response generated.",
            "selected_files": selected_files,
            "symbols_with_code": symbols_with_code,
            "rule_file": rule_name or None,
        }
