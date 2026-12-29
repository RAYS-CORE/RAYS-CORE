"""Tests for Team 2 /init command and RAYS.md / AGENTS.md rule loading."""

import json
from pathlib import Path
from unittest.mock import MagicMock

from rays_core.chat_context_pipeline import (
    DEFAULT_RULE_MAX_LINES,
    ChatContextPipeline,
    build_rays_md,
    format_rule_context,
    load_rule_file,
    write_rays_md,
)
from rays_core.planning import Planner


def test_build_rays_md_python_repo(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project.optional-dependencies]\ndev = ["pytest>=7"]\n', encoding="utf-8"
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")
    wf_dir = tmp_path / ".github" / "workflows"
    wf_dir.mkdir(parents=True)
    (wf_dir / "ci.yml").write_text("name: CI\n", encoding="utf-8")

    md = build_rays_md(tmp_path)
    assert f"# {tmp_path.name}" in md
    assert "python -m pytest tests/ -q" in md
    assert 'python -m pip install -e ".[dev]"' in md
    assert "`src/`" in md
    assert "`tests/`" in md
    assert "ci.yml" in md
    assert len(md.splitlines()) <= DEFAULT_RULE_MAX_LINES


def test_build_rays_md_node_repo(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps({"scripts": {"dev": "vite", "build": "tsc", "test": "vitest"}}),
        encoding="utf-8",
    )
    md = build_rays_md(tmp_path)
    assert "npm run dev" in md
    assert "npm run build" in md
    assert "npm run test" in md


def test_build_rays_md_empty_repo(tmp_path: Path) -> None:
    md = build_rays_md(tmp_path)
    assert "No standard manifest commands detected" in md
    assert len(md.splitlines()) <= DEFAULT_RULE_MAX_LINES


def test_write_rays_md_preserves_existing_without_force(tmp_path: Path) -> None:
    first = write_rays_md(tmp_path)
    assert first["created"] is True
    target = tmp_path / "RAYS.md"
    target.write_text("# Custom rules\n- Keep me\n", encoding="utf-8")

    second = write_rays_md(tmp_path, force=False)
    assert second["created"] is False
    assert second["updated"] is False
    assert "Keep me" in target.read_text(encoding="utf-8")

    third = write_rays_md(tmp_path, force=True)
    assert third["updated"] is True
    assert "RAYS Project Guide" in target.read_text(encoding="utf-8")


def test_load_rule_file_prefers_rays_md_and_falls_back_to_agents_md(tmp_path: Path) -> None:
    assert load_rule_file(tmp_path) == ("", "")

    (tmp_path / "AGENTS.md").write_text("Use pytest.\n", encoding="utf-8")
    assert load_rule_file(tmp_path) == ("AGENTS.md", "Use pytest.")

    (tmp_path / "RAYS.md").write_text("Use uv run pytest.\n", encoding="utf-8")
    assert load_rule_file(tmp_path) == ("RAYS.md", "Use uv run pytest.")


def test_load_rule_file_truncates_to_max_lines(tmp_path: Path) -> None:
    (tmp_path / "RAYS.md").write_text("\n".join(f"line {i}" for i in range(250)), encoding="utf-8")
    name, content = load_rule_file(tmp_path, max_lines=200)
    assert name == "RAYS.md"
    assert len(content.splitlines()) == 200
    assert "truncated to 200 lines" in content


def test_chat_context_pipeline_injects_rule_file(tmp_path: Path) -> None:
    (tmp_path / "AGENTS.md").write_text("Always check tests/ before replying.\n", encoding="utf-8")
    ai_client = MagicMock()
    ai_client.generate_text.return_value = "ok"
    symbol_detector = MagicMock()
    symbol_detector._get_all_codebase_files.return_value = []
    symbol_detector.detect_affected_symbols.return_value = {}
    symbol_detector.finalize_symbol_selection.return_value = {"affected_symbols": []}
    symbol_detector.retrieve_code_chunks.return_value = []

    config = {
        "chat_mode_prompts": {"answer_with_files_and_symbols": "QUESTION: {user_prompt}"},
        "task_analysis_prompts": {"system_instructions": "SYSTEM_JSON"},
    }
    pipeline = ChatContextPipeline(tmp_path, tmp_path / ".rays", ai_client, symbol_detector, config)
    res = pipeline.respond("hi", "hi", {"task_type": "qa", "keywords": []}, [], "")

    assert res["rule_file"] == "AGENTS.md"
    called_prompt, called_system = ai_client.generate_text.call_args[0]
    assert "PROJECT RULES (AGENTS.md):" in called_prompt
    assert "Always check tests/ before replying." in called_prompt
    assert called_system == "SYSTEM_JSON"


def test_planner_injects_rule_file_and_keeps_json_system_prompt(tmp_path: Path) -> None:
    (tmp_path / "RAYS.md").write_text("Prefer minimal edits.\n", encoding="utf-8")
    ai_client = MagicMock()
    ai_client.generate_json.return_value = {
        "plan_summary": "test",
        "validation": {"within_permissions": True},
    }
    config = {
        "permission_planning_prompts": {
            "generate_implementation_plan": "REQ: {user_prompt} {task_summary} {previous_summaries} "
            "{num_symbols_to_edit} {num_files_to_edit} {num_files_to_create} "
            "{num_symbols_to_create} {max_lines_to_edit} {affected_symbols_code}"
        },
        "task_analysis_prompts": {"system_instructions": "JSON_ONLY"},
    }
    planner = Planner(tmp_path, tmp_path / ".rays", ai_client, config)
    planner.generate_implementation_plan(
        "add helper",
        {"task_type": "edit", "sds_score": 0.5, "ies_score": 0.5, "keywords": []},
        {
            "num_symbols_to_edit": 1,
            "num_files_to_edit": 1,
            "num_files_to_create": 0,
            "num_symbols_to_create": 0,
            "max_lines_to_edit": 20,
        },
        [],
    )

    called_prompt, called_system = ai_client.generate_json.call_args[0]
    assert "PROJECT RULES (RAYS.md):" in called_prompt
    assert "Prefer minimal edits." in called_prompt
    assert called_system == "JSON_ONLY"


def test_format_rule_context_empty(tmp_path: Path) -> None:
    assert format_rule_context(tmp_path) == ("", "")
