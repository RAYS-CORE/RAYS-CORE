"""Shared container tests: loading, unique names, read-only isolation, parity, and PR guard."""

from __future__ import annotations

import ast
import importlib
import inspect
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
BRIDGE_SRC = REPO_ROOT / "Electron_app" / "RAYS-Studio" / "bridge" / "src"
SCRIPTS_DIR = REPO_ROOT / "scripts"

for extra_path in (BRIDGE_SRC, SCRIPTS_DIR):
    if str(extra_path) not in sys.path:
        sys.path.insert(0, str(extra_path))

import check_team_pr  # noqa: E402
from rays_bridge.ws_bridge import GUIBridgeRuntime  # noqa: E402
from rays_core import commands  # noqa: E402
from rays_core.commands import (  # noqa: E402
    BUILTIN_COMMANDS,
    CommandContext,
    CommandRegistry,
    dispatch_cli_command,
    dispatch_gui_command,
    get_load_errors,
    has_command,
    list_commands,
    list_commands_metadata,
)


class _FakeAIClient:
    def __init__(self) -> None:
        self.provider = "fake"
        self.model = "fake-model"
        self.base_url = "http://127.0.0.1:0"
        self.api_key = "should-not-leak"
        self.num_ctx = 4096
        self.calls: list[tuple[str, str | None]] = []

    def generate_text(self, prompt: str, system_prompt: str | None = None) -> str:
        self.calls.append((prompt, system_prompt))
        return f"reply:{prompt}"


class _FakeRays:
    def __init__(self, root: Path) -> None:
        self.codebase_root = root
        self.ai_client = _FakeAIClient()
        self.config = {"llm": {"provider": "fake", "model": "fake-model"}, "nested": {"items": [1, 2]}}
        self.execution_mode = "autonomous"
        self.called: list[str] = []
        self.agent_orchestrator = SimpleNamespace(
            list_mcp_status=lambda: "mcp-ok",
            run=lambda user_prompt="": self.called.append(f"agent:{user_prompt}"),
        )
        self.mcp_manager = SimpleNamespace()
        self.skills_orchestrator = SimpleNamespace()

    def run(self, prompt: str) -> None:
        self.called.append(f"code:{prompt}")

    def run_chat_mode(self, prompt: str) -> None:
        self.called.append(f"chat:{prompt}")

    def set_execution_mode(self, mode: str) -> None:
        self.called.append(f"mode:{mode}")


class _RecordingBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict | None]] = []

    def emit(self, event_type: str, payload: dict | None = None) -> None:
        self.events.append((event_type, payload))

    def snapshot_tree(self, workspace_root: Path) -> list[dict]:
        return []


def _wait_for_idle(bus: _RecordingBus, timeout: float = 3.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if any(et == "session_status" and (pl or {}).get("status") == "idle" for et, pl in bus.events):
            return
        time.sleep(0.01)
    raise AssertionError(f"Timed out waiting for idle status; saw events: {bus.events}")


def test_auto_discovery_loads_all_12_unique_commands() -> None:
    errors = get_load_errors()
    assert errors == {}, f"Unexpected team module load errors: {errors}"

    specs = list_commands(gui_only=False)
    names = [spec.name for spec in specs]
    assert len(names) == 12
    assert len(names) == len(set(names))
    assert not (set(names) & BUILTIN_COMMANDS)


def test_registry_rejects_duplicates_and_builtins() -> None:
    reg = CommandRegistry()
    reg.register("/alpha", lambda ctx: "ok", "test alpha", team="Team X")
    with pytest.raises(ValueError):
        reg.register("/alpha", lambda ctx: "dup", "duplicate", team="Team Y")
    for builtin in ("/code", "/chat", "/mcp", "/help", "/exit"):
        with pytest.raises(ValueError):
            reg.register(builtin, lambda ctx: "nope", "collision", team="Team Z")
    with pytest.raises(ValueError):
        reg.register("no-slash", lambda ctx: "nope", "bad name")


def test_all_commands_return_text(tmp_path: Path) -> None:
    rays = _FakeRays(tmp_path)
    for spec in list_commands(gui_only=False):
        arg = "hello" if spec.has_args else ""
        title, output = dispatch_cli_command(spec.name, arg, f"{spec.name} {arg}".strip(), rays)
        assert isinstance(title, str) and title.strip()
        assert isinstance(output, str) and output.strip()
    assert rays.called == []


def test_ai_client_generate_text_exists_and_readonly_proxy_isolates(tmp_path: Path) -> None:
    ai_source = (REPO_ROOT / "src" / "rays_core" / "ai_client.py").read_text(encoding="utf-8")
    tree = ast.parse(ai_source)
    method_node = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "generate_text":
            method_node = node
            break
    assert method_node is not None, "AIClient.generate_text must exist in ai_client.py"
    arg_names = [a.arg for a in method_node.args.args]
    assert arg_names == ["self", "prompt", "system_prompt"]

    rays = _FakeRays(tmp_path)
    reg = CommandRegistry()
    ctx = reg.build_context("hi", "/probe hi", rays, surface="cli")

    assert ctx.ai_client is not None
    assert ctx.ai_client.generate_text("ping", system_prompt="sys") == "reply:ping"
    assert rays.ai_client.calls == [("ping", "sys")]

    with pytest.raises(AttributeError):
        ctx.ai_client.model = "mutated"  # type: ignore[misc]
    with pytest.raises(AttributeError):
        _ = ctx.ai_client.api_key  # type: ignore[attr-defined]
    with pytest.raises(AttributeError):
        rays_mut = ctx.rays
        rays_mut.execution_mode = "ask"
    with pytest.raises(AttributeError):
        _ = ctx.rays.agent_orchestrator
    with pytest.raises(AttributeError):
        _ = ctx.rays.run
    with pytest.raises(AttributeError):
        _ = ctx.rays.set_execution_mode
    with pytest.raises(AttributeError):
        _ = ctx.rays.ai_client
    with pytest.raises(AttributeError):
        _ = ctx.rays.config
    with pytest.raises(TypeError):
        ctx.config["llm"]["model"] = "mutated"  # type: ignore[index]
    assert isinstance(ctx.config["nested"]["items"], tuple)

    # Handler exception must be isolated and returned as text.
    def _boom(_ctx: CommandContext) -> str:
        raise RuntimeError("kaboom")

    reg.register("/boom", _boom, "boom test")
    title, out = reg.execute("/boom", "", "/boom", rays, surface="cli")
    assert isinstance(title, str) and "kaboom" in out


def test_gui_filtering_excludes_cli_only_commands() -> None:
    meta = list_commands_metadata(gui_only=True)
    names = [item["name"] for item in meta]
    assert "/code" in names
    assert "/chat" in names
    assert "/mcp" in names
    assert "/doctor" in names
    assert "/btw" in names
    assert "/theme" not in names
    assert "/exit" not in names
    assert "/clear" not in names
    assert has_command("/theme", gui_only=False) is True
    assert has_command("/theme", gui_only=True) is False


def test_gui_bridge_parity_for_code_chat_mcp_and_container(tmp_path: Path) -> None:
    bus = _RecordingBus()
    runtime = GUIBridgeRuntime(
        workspace_root=tmp_path,
        config_path=str(tmp_path / "config.yaml"),
        bus=bus,
    )
    runtime.rays = _FakeRays(tmp_path)
    runtime._ready = True

    assert runtime._resolve_prompt_execution("/code fix bug", "agent") == ("fix bug", "code")
    assert runtime._resolve_prompt_execution("/chat explain", "agent") == ("explain", "chat")
    assert runtime._resolve_prompt_execution("/mcp", "agent") == (None, "mcp")
    assert runtime._resolve_prompt_execution("plain prompt", "agent") == ("plain prompt", "agent")
    assert runtime._resolve_prompt_execution("/", "agent") == ("/", "container_command")
    assert runtime._resolve_prompt_execution("/doctor", "agent") == ("/doctor", "container_command")
    # CLI-only /theme must NOT be routed as a GUI container command.
    assert runtime._resolve_prompt_execution("/theme", "agent") == ("/theme", "agent")

    for prompt, expected_call in (
        ("/code fix bug", "code:fix bug"),
        ("/chat explain", "chat:explain"),
    ):
        bus.events.clear()
        runtime.run_prompt(prompt, mode="agent")
        _wait_for_idle(bus)
        assert runtime.rays.called[-1] == expected_call

    bus.events.clear()
    runtime.run_prompt("/mcp", mode="agent")
    _wait_for_idle(bus)
    assert any(et == "chat_message" and (pl or {}).get("title") == "MCP Status" for et, pl in bus.events)

    before_called = list(runtime.rays.called)
    bus.events.clear()
    runtime.run_prompt("/doctor", mode="agent")
    _wait_for_idle(bus)
    assert runtime.rays.called == before_called
    assert any(et == "chat_message" and (pl or {}).get("title") == "Diagnostics (/doctor)" for et, pl in bus.events)

    title, text = dispatch_gui_command("/", runtime.rays)
    assert title == "Available Commands"
    assert "/doctor" in text and "/theme" not in text


def test_cli_rays_main_dispatches_builtins_before_container() -> None:
    source = (REPO_ROOT / "src" / "rays_core" / "rays_main.py").read_text(encoding="utf-8")
    code_idx = source.index("elif cmd == '/code':")
    chat_idx = source.index("elif cmd == '/chat':")
    mcp_idx = source.index("elif cmd == '/mcp':")
    slash_idx = source.index("elif cmd == '/':")
    container_idx = source.index('elif __import__("rays_core.commands", fromlist=["has_command"]).has_command(cmd):')
    else_idx = source.index("Unknown command: {cmd}")
    assert code_idx < slash_idx < container_idx < else_idx
    assert chat_idx < slash_idx
    assert mcp_idx < slash_idx
    assert "format_cli_help" not in source
    assert source.count("elif cmd == '/help':") == 1


def test_cli_slash_dropdown_suggests_btw_without_duplicates(capsys: pytest.CaptureFixture[str]) -> None:
    from prompt_toolkit.document import Document
    from rays_core import rays_ui

    source = (REPO_ROOT / "src" / "rays_core" / "rays_main.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    startup_block = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and any(
            isinstance(stmt, ast.ImportFrom)
            and stmt.module == "rays_core.commands"
            and any(alias.asname == "_list_container_commands" for alias in stmt.names)
            for stmt in node.body
        ):
            startup_block = ast.Module(body=[node], type_ignores=[])
            break
    assert startup_block is not None, "Expected startup SLASH_COMMANDS registration block in rays_main.py"

    original = list(rays_ui.SLASH_COMMANDS)
    try:
        code = compile(startup_block, str(REPO_ROOT / "src" / "rays_core" / "rays_main.py"), "exec")
        # Execute twice to verify idempotency (no duplicate entries).
        exec(code, {"rays_ui": rays_ui})
        exec(code, {"rays_ui": rays_ui})

        tokens = [entry[0].split()[0].lower() for entry in rays_ui.SLASH_COMMANDS]
        assert tokens.count("/btw") == 1
        for spec in list_commands(gui_only=False):
            assert tokens.count(spec.name) == 1

        dropdown = rays_ui._build_slash_dropdown_text("/bt", 0)
        dropdown_text = "".join(fragment[1] for fragment in dropdown)
        assert "/btw" in dropdown_text

        completer = rays_ui.SlashCommandCompleter()
        completions = list(completer.get_completions(Document("/bt"), None))
        assert any(item.display_text.startswith("/btw") and item.text == "/btw " for item in completions)

        capsys.readouterr()
        rays_ui.print_help()
        help_out = capsys.readouterr().out
        assert help_out.count("/btw") == 1
    finally:
        rays_ui.SLASH_COMMANDS[:] = original


def test_team_pr_guard_rules() -> None:
    ok_payload = {
        "files": [
            {"filename": "src/rays_core/commands/team_01_btw.py", "status": "modified"},
            {"filename": "tests/commands/test_team_01.py", "status": "modified"},
        ],
        "contents": {
            "src/rays_core/commands/team_01_btw.py": "def f():\n    return 'ok'\n",
            "tests/commands/test_team_01.py": "def test_f():\n    assert True\n",
        },
    }
    assert check_team_pr.check_pr_payload(ok_payload) == []

    # Rejects core edits
    bad_core = {
        "files": [{"filename": "src/rays_core/rays_main.py", "status": "modified"}],
        "contents": {},
    }
    assert check_team_pr.check_pr_payload(bad_core)

    # Rejects renames from core files
    bad_rename = {
        "files": [
            {
                "filename": "src/rays_core/commands/team_01_sneaky.py",
                "previous_filename": "src/rays_core/rays_main.py",
                "status": "renamed",
            }
        ],
        "contents": {"src/rays_core/commands/team_01_sneaky.py": "x = 1\n"},
    }
    assert check_team_pr.check_pr_payload(bad_rename)

    # Rejects mixing multiple team IDs
    bad_mix = {
        "files": [
            {"filename": "src/rays_core/commands/team_01_a.py", "status": "added"},
            {"filename": "src/rays_core/commands/team_02_b.py", "status": "added"},
        ],
        "contents": {
            "src/rays_core/commands/team_01_a.py": "x = 1\n",
            "src/rays_core/commands/team_02_b.py": "y = 2\n",
        },
    }
    assert check_team_pr.check_pr_payload(bad_mix)

    # Rejects dependency manifest changes
    bad_dep = {
        "files": [{"filename": "pyproject.toml", "status": "modified"}],
        "contents": {},
    }
    assert check_team_pr.check_pr_payload(bad_dep)

    # Rejects syntax errors
    bad_syntax = {
        "files": [{"filename": "src/rays_core/commands/team_03_bad.py", "status": "added"}],
        "contents": {"src/rays_core/commands/team_03_bad.py": "def broken(:\n"},
    }
    assert check_team_pr.check_pr_payload(bad_syntax)

    # Rejects input() and builtins.input()
    for snippet in ("x = input('name: ')\n", "import builtins\nx = builtins.input()\n"):
        bad_input = {
            "files": [{"filename": "src/rays_core/commands/team_04_in.py", "status": "added"}],
            "contents": {"src/rays_core/commands/team_04_in.py": snippet},
        }
        assert check_team_pr.check_pr_payload(bad_input)
