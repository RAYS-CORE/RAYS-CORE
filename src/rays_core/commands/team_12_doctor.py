"""Team 12 starter command: /doctor (read-only environment health checks)."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

from .registry import CommandContext, register_command


def _check_config_yaml(ctx: CommandContext) -> str:
    candidates = [
        ctx.codebase_root / "src" / "rays_core" / "config.yaml",
        Path(__file__).resolve().parent.parent / "config.yaml",
    ]
    try:
        from rays_core.config_locator import resolve_config_path

        resolved = Path(resolve_config_path(None))
        candidates.insert(0, resolved)
    except Exception:
        pass
    for path in candidates:
        if path.is_file():
            return f"OK ({path})"
    return "WARN (config.yaml not found)"


def _check_mcp_json() -> str:
    mcp_path = Path.home() / ".rays" / "mcp.json"
    if not mcp_path.is_file():
        return f"INFO (not present: {mcp_path})"
    try:
        data = json.loads(mcp_path.read_text(encoding="utf-8", errors="replace"))
    except Exception as exc:
        return f"FAIL (invalid JSON in {mcp_path}: {exc})"
    count = len(data.get("mcp_servers", data)) if isinstance(data, (dict, list)) else 0
    return f"OK ({mcp_path}, {count} entry/entries)"


def _check_ollama() -> str:
    url = "http://127.0.0.1:11434/api/tags"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=1.0) as resp:
            status = getattr(resp, "status", 200)
            return f"OK (HTTP {status} at 127.0.0.1:11434)"
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return f"WARN (unreachable at 127.0.0.1:11434: {exc})"


def handle_doctor(ctx: CommandContext) -> str:
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    lines = [
        "RAYS Environment Diagnostics (read-only):",
        "",
        f"  Python:      OK ({py_ver})",
        f"  config.yaml: {_check_config_yaml(ctx)}",
        f"  mcp.json:    {_check_mcp_json()}",
        f"  Ollama:      {_check_ollama()}",
    ]
    return "\n".join(lines)


register_command(
    name="/doctor",
    handler=handle_doctor,
    description="Check Python, config.yaml, mcp.json, and Ollama status",
    usage="/doctor",
    team="Team 12",
    has_args=False,
    supports_gui=True,
    title="Diagnostics (/doctor)",
)
