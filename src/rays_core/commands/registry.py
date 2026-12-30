"""Core registry, metadata, and read-only isolation for RAYS slash commands."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Optional

COMMAND_NAME_RE = re.compile(r"^/[a-z][a-z0-9_-]*$")

BUILTIN_COMMANDS: frozenset[str] = frozenset(
    {
        "/help",
        "/exit",
        "/quit",
        "/code",
        "/mcp",
        "/model",
        "/mode",
        "/chat",
        "/done",
        "/git",
        "/clear",
        "/tui",
        "/skills",
        "/bg",
        "/general_conversation_start",
        "/gc_start",
        "/gc",
        "/general_conversation_exit",
        "/gc_exit",
        "/gc_list",
        "/gc_connect",
        "/general_conversation_connect",
        "/gc_add",
        "/gc_disconnect",
        "/general_conversation_disconnect",
        "/gc_remove",
        "/voice",
    }
)

STUDIO_BUILTIN_METADATA: tuple[dict[str, Any], ...] = (
    {
        "name": "/code",
        "description": "Execute autonomous coding pipeline",
        "usage": "/code <task>",
        "team": "core",
        "hasArgs": True,
        "supportsGui": True,
        "builtin": True,
    },
    {
        "name": "/chat",
        "description": "Read-only contextual Q&A (no file edits)",
        "usage": "/chat <question>",
        "team": "core",
        "hasArgs": True,
        "supportsGui": True,
        "builtin": True,
    },
    {
        "name": "/mcp",
        "description": "List MCP servers and connection status",
        "usage": "/mcp",
        "team": "core",
        "hasArgs": False,
        "supportsGui": True,
        "builtin": True,
    },
)

BLOCKED_RAYS_ATTRS: frozenset[str] = frozenset(
    {
        "run",
        "run_chat_mode",
        "set_execution_mode",
        "agent_orchestrator",
        "mcp_manager",
        "skills_orchestrator",
        "executor",
        "terminal_engine",
        "planner",
        "anchorer",
        "memory_mgr",
        "indexer",
        "symbol_detector",
        "permission_mgr",
        "chat_context_pipeline",
        "ai_client",
        "embedding_ai_client",
        "config",
        "skeleton_symbol_filler",
    }
)

MUTATING_METHOD_PREFIXES: tuple[str, ...] = (
    "set_",
    "add_",
    "remove_",
    "delete_",
    "del_",
    "update",
    "write",
    "save",
    "put_",
    "pop",
    "clear",
    "append",
    "extend",
    "insert",
    "reset",
    "execute",
    "run",
    "dispatch",
    "shutdown",
    "connect",
    "disconnect",
    "reload",
    "create_",
    "modify_",
    "patch_",
    "apply_",
)

_IMMUTABLE_TYPES = (str, int, float, bool, bytes, Path, type(None))


def freeze_value(value: Any, _seen: Optional[set[int]] = None) -> Any:
    """Recursively convert mutable containers into immutable read-only views."""
    if isinstance(value, _IMMUTABLE_TYPES):
        return value
    if isinstance(value, (MappingProxyType, ReadOnlyObject, ReadOnlyAIClient)):
        return value

    seen = _seen if _seen is not None else set()
    obj_id = id(value)
    if obj_id in seen:
        return None
    seen.add(obj_id)
    try:
        if isinstance(value, Mapping):
            return MappingProxyType(
                {freeze_value(k, seen): freeze_value(v, seen) for k, v in value.items()}
            )
        if isinstance(value, (list, tuple)):
            return tuple(freeze_value(item, seen) for item in value)
        if isinstance(value, (set, frozenset)):
            return frozenset(freeze_value(item, seen) for item in value)
        return ReadOnlyObject(value)
    finally:
        seen.discard(obj_id)


class ReadOnlyAIClient:
    """Read-only proxy exposing only non-mutating metadata and generate_text."""

    __slots__ = ("_client",)

    def __init__(self, client: Any) -> None:
        object.__setattr__(self, "_client", client)

    @property
    def model(self) -> str:
        return str(getattr(object.__getattribute__(self, "_client"), "model", ""))

    @property
    def provider(self) -> str:
        return str(getattr(object.__getattribute__(self, "_client"), "provider", ""))

    @property
    def base_url(self) -> str:
        return str(getattr(object.__getattribute__(self, "_client"), "base_url", ""))

    @property
    def num_ctx(self) -> int:
        raw = getattr(object.__getattribute__(self, "_client"), "num_ctx", 0)
        try:
            return int(raw)
        except (TypeError, ValueError):
            return 0

    def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        client = object.__getattribute__(self, "_client")
        fn = getattr(client, "generate_text", None)
        if not callable(fn):
            raise RuntimeError("Configured AI client does not support generate_text().")
        result = fn(prompt, system_prompt=system_prompt)
        return "" if result is None else str(result)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError(f"ReadOnlyAIClient is immutable; cannot set '{name}'.")

    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"ReadOnlyAIClient is immutable; cannot delete '{name}'.")

    def __repr__(self) -> str:
        return f"<ReadOnlyAIClient provider={self.provider!r} model={self.model!r}>"


class ReadOnlyObject:
    """Read-only proxy blocking attribute writes, private attrs, and pipeline handles."""

    __slots__ = ("_target",)

    def __init__(self, target: Any) -> None:
        object.__setattr__(self, "_target", target)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(f"Access to private attribute '{name}' is blocked.")
        if name in BLOCKED_RAYS_ATTRS:
            raise AttributeError(f"Access to pipeline handle '{name}' is blocked.")
        if name.startswith(MUTATING_METHOD_PREFIXES):
            raise AttributeError(f"Access to mutating member '{name}' is blocked.")
        target = object.__getattribute__(self, "_target")
        value = getattr(target, name)
        if callable(value):
            raise AttributeError(f"Calling method '{name}' on read-only proxy is blocked.")
        return freeze_value(value)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError(f"ReadOnlyObject is immutable; cannot set '{name}'.")

    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"ReadOnlyObject is immutable; cannot delete '{name}'.")

    def __repr__(self) -> str:
        target = object.__getattribute__(self, "_target")
        return f"<ReadOnlyObject {type(target).__name__}>"


@dataclass(frozen=True)
class CommandContext:
    """Frozen, read-only execution context passed to every team slash command."""

    args: str
    raw_input: str
    codebase_root: Path
    rays: Any
    ai_client: Optional[ReadOnlyAIClient]
    config: Mapping[str, Any]
    surface: str = "cli"

    def __post_init__(self) -> None:
        root = self.codebase_root if isinstance(self.codebase_root, Path) else Path(str(self.codebase_root))
        object.__setattr__(self, "codebase_root", root)

        if self.rays is not None and not isinstance(self.rays, ReadOnlyObject):
            object.__setattr__(self, "rays", ReadOnlyObject(self.rays))

        if self.ai_client is not None and not isinstance(self.ai_client, ReadOnlyAIClient):
            object.__setattr__(self, "ai_client", ReadOnlyAIClient(self.ai_client))

        frozen_cfg = freeze_value(self.config if self.config is not None else {})
        if not isinstance(frozen_cfg, MappingProxyType):
            frozen_cfg = MappingProxyType({})
        object.__setattr__(self, "config", frozen_cfg)


@dataclass(frozen=True)
class CommandSpec:
    """Registration metadata and handler for a container slash command."""

    name: str
    handler: Callable[[CommandContext], str]
    description: str
    usage: str = ""
    team: str = ""
    has_args: bool = False
    supports_gui: bool = True
    title: str = ""

    def to_metadata(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "usage": self.usage or self.name,
            "team": self.team,
            "hasArgs": self.has_args,
            "supportsGui": self.supports_gui,
            "builtin": False,
        }


class CommandRegistry:
    """Registry managing container slash commands with strict collision checks."""

    def __init__(self) -> None:
        self._commands: dict[str, CommandSpec] = {}

    def register(
        self,
        name: str,
        handler: Callable[[CommandContext], str],
        description: str,
        *,
        usage: str = "",
        team: str = "",
        has_args: bool = False,
        supports_gui: bool = True,
        title: str = "",
    ) -> CommandSpec:
        normalized = (name or "").strip().lower()
        if not COMMAND_NAME_RE.match(normalized):
            raise ValueError(
                f"Invalid command name {name!r}. Must match {COMMAND_NAME_RE.pattern}."
            )
        if normalized in BUILTIN_COMMANDS:
            raise ValueError(
                f"Command {normalized!r} collides with a built-in RAYS command."
            )
        if normalized in self._commands:
            existing = self._commands[normalized]
            raise ValueError(
                f"Duplicate command {normalized!r} (already registered by team {existing.team!r})."
            )
        if not callable(handler):
            raise TypeError(f"Handler for command {normalized!r} must be callable.")

        spec = CommandSpec(
            name=normalized,
            handler=handler,
            description=(description or "").strip(),
            usage=(usage or normalized).strip(),
            team=(team or "").strip(),
            has_args=bool(has_args),
            supports_gui=bool(supports_gui),
            title=(title or normalized).strip(),
        )
        self._commands[normalized] = spec
        return spec

    def get(self, name: str, *, gui_only: bool = False) -> Optional[CommandSpec]:
        normalized = (name or "").strip().lower()
        spec = self._commands.get(normalized)
        if spec is None:
            return None
        if gui_only and not spec.supports_gui:
            return None
        return spec

    def has(self, name: str, *, gui_only: bool = False) -> bool:
        return self.get(name, gui_only=gui_only) is not None

    def list_commands(self, *, gui_only: bool = False) -> list[CommandSpec]:
        specs = sorted(self._commands.values(), key=lambda item: item.name)
        if gui_only:
            specs = [spec for spec in specs if spec.supports_gui]
        return specs

    def list_metadata(
        self,
        *,
        gui_only: bool = False,
        include_builtins: bool = True,
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if include_builtins:
            items.extend(dict(meta) for meta in STUDIO_BUILTIN_METADATA)
        for spec in self.list_commands(gui_only=gui_only):
            items.append(spec.to_metadata())
        return items

    def format_help(self, *, gui_only: bool = False) -> str:
        specs = self.list_commands(gui_only=gui_only)
        if not specs:
            return ""
        header = "  Team Commands (GUI)" if gui_only else "  Team Commands"
        lines = [header, ""]
        for spec in specs:
            label = spec.usage or spec.name
            team_suffix = f" [{spec.team}]" if spec.team else ""
            lines.append(f"    {label:<28} {spec.description}{team_suffix}")
        lines.append("")
        return "\n".join(lines)

    def build_context(
        self,
        args: str,
        raw_input: str,
        rays: Any,
        *,
        surface: str = "cli",
    ) -> CommandContext:
        raw_root = getattr(rays, "codebase_root", None) if rays is not None else None
        codebase_root = Path(raw_root) if raw_root is not None else Path.cwd()
        raw_ai = getattr(rays, "ai_client", None) if rays is not None else None
        raw_config = getattr(rays, "config", None) if rays is not None else None
        return CommandContext(
            args=args,
            raw_input=raw_input,
            codebase_root=codebase_root,
            rays=ReadOnlyObject(rays) if rays is not None else None,
            ai_client=ReadOnlyAIClient(raw_ai) if raw_ai is not None else None,
            config=freeze_value(raw_config if raw_config is not None else {}),
            surface=surface,
        )

    def execute(
        self,
        name: str,
        args: str,
        raw_input: str,
        rays: Any,
        *,
        surface: str = "cli",
    ) -> tuple[str, str]:
        gui_only = surface == "gui"
        spec = self.get(name, gui_only=gui_only)
        if spec is None:
            return ("Unknown Command", f"Command {name} is not registered for {surface}.")
        ctx = self.build_context(args, raw_input, rays, surface=surface)
        try:
            result = spec.handler(ctx)
        except Exception as exc:
            return (spec.title, f"Command {spec.name} failed: {exc}")
        if result is None:
            return (spec.title, "")
        return (spec.title, result if isinstance(result, str) else str(result))


DEFAULT_REGISTRY = CommandRegistry()


def register_command(
    name: str,
    handler: Callable[[CommandContext], str],
    description: str,
    *,
    usage: str = "",
    team: str = "",
    has_args: bool = False,
    supports_gui: bool = True,
    title: str = "",
    registry: Optional[CommandRegistry] = None,
) -> CommandSpec:
    """Register a slash command on the default container registry (or a custom registry)."""
    target = DEFAULT_REGISTRY if registry is None else registry
    return target.register(
        name=name,
        handler=handler,
        description=description,
        usage=usage,
        team=team,
        has_args=has_args,
        supports_gui=supports_gui,
        title=title,
    )
