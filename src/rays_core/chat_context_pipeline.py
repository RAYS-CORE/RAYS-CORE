"""
Chat-mode context pipeline.

This pipeline is intentionally read-only and bypasses editing execution. It:
1) Selects relevant files from batched skeletons.
2) Retrieves symbol chunks using the existing symbol-detection pipeline.
3) Answers the user with full file contents + symbol chunks context.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from . import rays_ui
from .ai_client import AIClient
from .execution_context import RECENT_CHAT_TURNS, summarize_chat_history
from .file_skeleton import FileSkeletonGenerator
from .symbol_detection import SymbolDetector
from .workspace_paths import resolve_workspace_path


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
        self.turns: list[tuple[str, list[str]]] = []
        self.summary = ""
        self.pinned_files: list[str] = []
        self.context_chars = {"Request and memory": 0, "Files and rules": 0, "Symbol chunks": 0}

    def _context_report(self) -> str:
        system = self.config.get("task_analysis_prompts", {}).get("system_instructions") or ""
        sizes = dict(self.context_chars, System=len(system), Summary=len(self.summary))
        sizes["Verbatim turns"] = len("\n\n".join(text for text, _ in self.turns))
        tokens = {label: (size + 3) // 4 for label, size in sizes.items()}
        used, budget = sum(tokens.values()), self.ai_client.num_ctx
        lines = ["Estimated tokens (retained chat + latest retrieval, ~4 characters/token)"]
        lines.extend(f"{label}: {count:,}" for label, count in tokens.items())
        lines.extend([f"Used: {used:,} / {budget:,}", f"Free: {max(0, budget - used):,} tokens"])
        return "\n".join(lines)

    def _compact(self, focus: str) -> str:
        older, recent = self.turns[:-RECENT_CHAT_TURNS], self.turns[-RECENT_CHAT_TURNS:]
        summary, keys = self.summary, self.pinned_files
        if older:
            history = "\n\n".join(filter(None, [summary, *(text for text, _ in older)]))
            paths = sorted(set(keys).union(*(files for _, files in self.turns)))
            try:
                summary, keys = summarize_chat_history(self.ai_client, history, focus, paths)
            except Exception as exc:
                return f"Compaction failed. Original turns kept. {exc}"
            if len(summary) >= len(history):
                return "Summary would not shorten the conversation. Original turns kept."

        rules = ["AGENTS.md"] if (self.codebase_root / "AGENTS.md").is_file() else []
        rules_dir = self.codebase_root / ".agents" / "rules"
        rules.extend(str(p.relative_to(self.codebase_root)) for p in sorted(rules_dir.glob("*.md")))
        recent_paths = [path for _, files in recent for path in files]
        paths = list(dict.fromkeys(rules + keys + recent_paths))
        loaded = self._load_file_contents(paths)
        names = [file["file_path"] for file in loaded]
        self.summary, self.turns, self.pinned_files = summary, recent, paths
        self.context_chars = {
            "Request and memory": 0, "Files and rules": len(self._format_file_context(loaded)),
            "Symbol chunks": 0,
        }
        missing = [path for path in paths if path not in names]
        status = f"Older turns compacted: {len(older)}. Kept {len(recent)} verbatim."
        status += f" Reloaded: {', '.join(names) or 'none'}."
        if missing:
            status += f" Unavailable: {', '.join(missing)}."
        return status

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
            try:
                full_path = resolve_workspace_path(self.codebase_root, rel_path)
                if not full_path.is_file():
                    continue
                with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                    loaded.append({"file_path": rel_path, "content": f.read()})
            except (OSError, ValueError, RuntimeError):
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
        parts = user_prompt.strip().split(maxsplit=1)
        if parts and parts[0].lower() in ("/context", "/compact"):
            if parts[0].lower() == "/compact":
                answer = self._compact(parts[1] if len(parts) > 1 else "")
            else:
                answer = self._context_report()
            return {"answer": answer, "selected_files": [], "symbols_with_code": []}

        history = "\n\n".join(filter(None, [self.summary, *(text for text, _ in self.turns)]))
        if history:
            augmented_prompt += "\n\nPRIOR CHAT:\n" + history
        selected = self._select_relevant_files_from_skeletons(augmented_prompt, analysis)
        selected_files = list(dict.fromkeys([*selected, *self.pinned_files]))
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

        file_text = self._format_file_context(files_with_content)
        symbol_text = self._format_symbol_context(symbols_with_code)
        prompt = answer_template.format(
            user_prompt=user_prompt,
            augmented_prompt=augmented_prompt,
            task_type=analysis.get("task_type", "unknown"),
            keywords=", ".join(analysis.get("keywords", [])),
            num_files=len(files_with_content),
            selected_files=", ".join(selected_files) if selected_files else "None",
            files_content=file_text,
            num_symbols=len(symbols_with_code),
            symbols_with_code=symbol_text,
        )

        answer = self.ai_client.generate_text(prompt, system_prompt).strip()
        if answer:
            sources = [f["file_path"] for f in files_with_content if f["file_path"] in selected]
            sources.extend(s["file_path"] for s in symbols_with_code if s.get("file_path"))
            self.turns.append((f"User:\n{user_prompt}\nAssistant:\n{answer}", sources))
            self.context_chars = {
                "Request and memory": max(0, len(prompt) - len(history) - len(file_text) - len(symbol_text)),
                "Files and rules": len(file_text),
                "Symbol chunks": len(symbol_text),
            }
        return {
            "answer": answer or "No response generated.",
            "selected_files": selected_files,
            "symbols_with_code": symbols_with_code,
        }
