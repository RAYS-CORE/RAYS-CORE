"""Starter test for Team 2 command (/init)."""

from pathlib import Path

from rays_core.commands import dispatch_cli_command, has_command


def test_team_02_loads_and_returns_text(tmp_path: Path) -> None:
    assert has_command("/init")
    rays = type("FakeRays", (), {"codebase_root": tmp_path, "ai_client": None, "config": {}})()
    title, output = dispatch_cli_command("/init", "", "/init", rays)
    assert isinstance(title, str) and title.strip()
    assert isinstance(output, str) and output.strip()
