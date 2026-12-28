import { useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from "react";
import { createPortal } from "react-dom";
import { raysSessionStore, type SlashCommandInfo } from "@/services/raysSession";

const SLASH_QUERY_RE = /^\s*(\/[a-z0-9_-]*)$/i;

const DEFAULT_STUDIO_COMMANDS: SlashCommandInfo[] = [
  {
    name: "/code",
    description: "Execute autonomous coding pipeline",
    usage: "/code <task>",
    team: "core",
    hasArgs: true,
    supportsGui: true,
    builtin: true,
  },
  {
    name: "/chat",
    description: "Read-only contextual Q&A (no file edits)",
    usage: "/chat <question>",
    team: "core",
    hasArgs: true,
    supportsGui: true,
    builtin: true,
  },
  {
    name: "/mcp",
    description: "List MCP servers and connection status",
    usage: "/mcp",
    team: "core",
    hasArgs: false,
    supportsGui: true,
    builtin: true,
  },
];

type SlashCommandMenuProps = {
  input: string;
  onSelect: (value: string) => void;
  inputRef: RefObject<HTMLTextAreaElement | null>;
};

export function SlashCommandMenu({ input, onSelect, inputRef }: SlashCommandMenuProps) {
  const [commands, setCommands] = useState<SlashCommandInfo[]>(DEFAULT_STUDIO_COMMANDS);
  const [activeIndex, setActiveIndex] = useState(0);
  const [dismissedToken, setDismissedToken] = useState<string | null>(null);
  const [coords, setCoords] = useState<{ left: number; bottom: number; width: number } | null>(null);

  useEffect(() => {
    return raysSessionStore.subscribe((state) => {
      const incoming = state.slashCommands;
      if (Array.isArray(incoming) && incoming.length > 0) {
        setCommands(incoming.filter((cmd) => cmd.supportsGui !== false));
      } else {
        setCommands(DEFAULT_STUDIO_COMMANDS);
      }
    });
  }, []);

  const query = useMemo(() => {
    const match = SLASH_QUERY_RE.exec(input);
    return match ? match[1].toLowerCase() : null;
  }, [input]);

  useEffect(() => {
    if (dismissedToken !== null && query !== dismissedToken) {
      setDismissedToken(null);
    }
  }, [query, dismissedToken]);

  const filtered = useMemo(() => {
    if (!query) return [];
    const list = commands.filter((cmd) => cmd.supportsGui !== false);
    if (query === "/") return list;
    return list.filter((cmd) => cmd.name.toLowerCase().startsWith(query));
  }, [commands, query]);

  const isOpen = query !== null && dismissedToken !== query && filtered.length > 0;

  useEffect(() => {
    setActiveIndex(0);
  }, [query, filtered.length]);

  const isOpenRef = useRef(isOpen);
  const filteredRef = useRef(filtered);
  const activeIndexRef = useRef(activeIndex);
  const queryRef = useRef(query);
  const onSelectRef = useRef(onSelect);

  isOpenRef.current = isOpen;
  filteredRef.current = filtered;
  activeIndexRef.current = activeIndex;
  queryRef.current = query;
  onSelectRef.current = onSelect;

  const acceptCommand = (cmd: SlashCommandInfo) => {
    if (cmd.hasArgs) {
      setDismissedToken(null);
      onSelectRef.current(`${cmd.name} `);
    } else {
      setDismissedToken(cmd.name.toLowerCase());
      onSelectRef.current(cmd.name);
    }
  };

  const acceptCommandRef = useRef(acceptCommand);
  acceptCommandRef.current = acceptCommand;

  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (!isOpenRef.current) return;

      const items = filteredRef.current;
      if (items.length === 0) return;

      if (event.key === "ArrowDown") {
        event.preventDefault();
        event.stopPropagation();
        setActiveIndex((idx) => (idx + 1) % items.length);
        return;
      }

      if (event.key === "ArrowUp") {
        event.preventDefault();
        event.stopPropagation();
        setActiveIndex((idx) => (idx - 1 + items.length) % items.length);
        return;
      }

      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        setDismissedToken(queryRef.current);
        return;
      }

      if ((event.key === "Enter" && !event.shiftKey) || event.key === "Tab") {
        event.preventDefault();
        event.stopPropagation();
        const chosen = items[activeIndexRef.current] ?? items[0];
        if (chosen) {
          acceptCommandRef.current(chosen);
        }
      }
    };

    el.addEventListener("keydown", handleKeyDown, true);
    return () => {
      el.removeEventListener("keydown", handleKeyDown, true);
    };
  }, [inputRef]);

  useLayoutEffect(() => {
    if (!isOpen) {
      setCoords(null);
      return;
    }
    const updatePosition = () => {
      const el = inputRef.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      setCoords({
        left: rect.left,
        bottom: Math.max(8, window.innerHeight - rect.top + 8),
        width: Math.max(260, Math.min(rect.width, 520)),
      });
    };
    updatePosition();
    window.addEventListener("resize", updatePosition);
    window.addEventListener("scroll", updatePosition, true);
    return () => {
      window.removeEventListener("resize", updatePosition);
      window.removeEventListener("scroll", updatePosition, true);
    };
  }, [isOpen, inputRef, input]);

  if (!isOpen) return null;

  const popup = (
    <div
      role="listbox"
      aria-label="Slash commands"
      style={
        coords
          ? {
              position: "fixed",
              left: `${coords.left}px`,
              bottom: `${coords.bottom}px`,
              width: `${coords.width}px`,
              zIndex: 9999,
            }
          : {
              position: "fixed",
              left: "16px",
              bottom: "80px",
              width: "320px",
              zIndex: 9999,
            }
      }
      className="rounded-xl border border-white/10 bg-[#18181f]/95 backdrop-blur-md shadow-2xl py-1.5 max-h-64 overflow-y-auto"
    >
      {filtered.map((cmd, idx) => {
        const selected = idx === activeIndex;
        return (
          <button
            key={cmd.name}
            type="button"
            role="option"
            aria-selected={selected}
            onMouseEnter={() => setActiveIndex(idx)}
            onMouseDown={(e) => {
              e.preventDefault();
              acceptCommand(cmd);
            }}
            className={`w-full px-3 py-1.5 text-left flex items-baseline gap-2.5 text-xs transition-colors ${
              selected ? "bg-white/[0.1] text-white" : "text-foreground/85 hover:bg-white/[0.06]"
            }`}
          >
            <span className="font-mono font-semibold text-rays-pink shrink-0">{cmd.usage || cmd.name}</span>
            <span className="text-[11px] text-muted-foreground truncate flex-1">{cmd.description}</span>
            {cmd.team && cmd.team !== "core" && (
              <span className="text-[10px] font-mono text-muted-foreground/70 shrink-0">{cmd.team}</span>
            )}
          </button>
        );
      })}
    </div>
  );

  return typeof document !== "undefined" ? createPortal(popup, document.body) : null;
}
