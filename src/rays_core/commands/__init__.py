"""Shared slash-command container package with isolated team_*.py auto-discovery."""

from __future__ import annotations

import importlib
import pkgutil
import sys
from pathlib import Path
from typing import Any

from .registry import (
    BUILTIN_COMMANDS,
    DEFAULT_REGISTRY,
    STUDIO_BUILTIN_METADATA,
    CommandContext,
    CommandRegistry,
    CommandSpec,
    ReadOnlyAIClient,
    ReadOnlyObject,
    freeze_value,
    register_command,
)

_LOAD_ERRORS: dict[str, str] = {}
_DISCOVERED = False


def _discover_module_names() -> list[str]:
    names: set[str] = set()
    package_prefix = f"{__name__}."

    # 1. Standard pkgutil discovery
    try:
        for module_info in pkgutil.iter_modules(__path__):
            if module_info.name.startswith("team_"):
                names.add(module_info.name)
    except Exception:
        pass

    # 2. Direct filesystem glob (editable checkouts / extraResources source dir)
    try:
        pkg_dir = Path(__file__).resolve().parent
        for path in pkg_dir.glob("team_*.py"):
            if path.is_file():
                names.add(path.stem)
    except Exception:
        pass

    # 3. PyInstaller frozen importer TOC inspection
    for finder in sys.meta_path:
        toc = getattr(finder, "toc", None)
        if not toc:
            continue
        try:
            for entry in toc:
                if not isinstance(entry, str):
                    continue
                if entry.startswith(package_prefix):
                    leaf = entry[len(package_prefix) :]
                    if leaf.startswith("team_") and "." not in leaf:
                        names.add(leaf)
        except Exception:
            continue

    return sorted(names)


def discover_team_modules(*, force: bool = False) -> dict[str, str]:
    """Import every team_*.py module in isolation so one broken module cannot crash RAYS."""
    global _DISCOVERED
    if _DISCOVERED and not force:
        return dict(_LOAD_ERRORS)

    _DISCOVERED = True
    for mod_name in _discover_module_names():
        full_name = f"{__name__}.{mod_name}"
        if full_name in sys.modules and not force:
            continue
        try:
            importlib.import_module(full_name)
        except Exception as exc:
            _LOAD_ERRORS[mod_name] = f"{type(exc).__name__}: {exc}"
    return dict(_LOAD_ERRORS)


def get_load_errors() -> dict[str, str]:
    """Return a copy of any per-module discovery errors recorded during startup."""
    return dict(_LOAD_ERRORS)


def has_command(name: str, *, gui_only: bool = False) -> bool:
    return DEFAULT_REGISTRY.has(name, gui_only=gui_only)


def list_commands(*, gui_only: bool = False) -> list[CommandSpec]:
    return DEFAULT_REGISTRY.list_commands(gui_only=gui_only)


def list_commands_metadata(
    *,
    gui_only: bool = False,
    include_builtins: bool = True,
) -> list[dict[str, Any]]:
    return DEFAULT_REGISTRY.list_metadata(
        gui_only=gui_only,
        include_builtins=include_builtins,
    )


def format_cli_help() -> str:
    return DEFAULT_REGISTRY.format_help(gui_only=False)


def format_gui_help() -> str:
    lines = ["  Built-in Studio Commands", ""]
    for meta in STUDIO_BUILTIN_METADATA:
        lines.append(f"    {meta['usage']:<28} {meta['description']}")
    lines.append("")
    team_help = DEFAULT_REGISTRY.format_help(gui_only=True)
    if team_help:
        lines.append(team_help)
    return "\n".join(lines).rstrip()


def dispatch_cli_command(
    cmd: str,
    args: str,
    raw_input: str,
    rays: Any,
) -> tuple[str, str]:
    return DEFAULT_REGISTRY.execute(cmd, args, raw_input, rays, surface="cli")


def dispatch_gui_command(raw_input: str, rays: Any) -> tuple[str, str]:
    text = (raw_input or "").strip()
    parts = text.split(None, 1)
    cmd = parts[0].lower() if parts else ""
    args = parts[1].strip() if len(parts) > 1 else ""
    if cmd == "/":
        return ("Available Commands", format_gui_help())
    return DEFAULT_REGISTRY.execute(cmd, args, raw_input, rays, surface="gui")


discover_team_modules()

__all__ = [
    "BUILTIN_COMMANDS",
    "DEFAULT_REGISTRY",
    "STUDIO_BUILTIN_METADATA",
    "CommandContext",
    "CommandRegistry",
    "CommandSpec",
    "ReadOnlyAIClient",
    "ReadOnlyObject",
    "discover_team_modules",
    "dispatch_cli_command",
    "dispatch_gui_command",
    "format_cli_help",
    "format_gui_help",
    "freeze_value",
    "get_load_errors",
    "has_command",
    "list_commands",
    "list_commands_metadata",
    "register_command",
]
