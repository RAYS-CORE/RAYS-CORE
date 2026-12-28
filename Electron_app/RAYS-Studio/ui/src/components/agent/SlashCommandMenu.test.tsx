import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { AgentChat } from "@/components/agent/AgentChat";
import { AgentPanel } from "@/components/ide/AgentPanel";
import { raysSessionStore, type SlashCommandInfo } from "@/services/raysSession";

const TEST_COMMANDS: SlashCommandInfo[] = [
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
  {
    name: "/doctor",
    description: "Check Python, config.yaml, mcp.json, and Ollama status",
    usage: "/doctor",
    team: "Team 12",
    hasArgs: false,
    supportsGui: true,
    builtin: false,
  },
  {
    name: "/theme",
    description: "List CLI palette presets (CLI only)",
    usage: "/theme [preset]",
    team: "Team 10",
    hasArgs: true,
    supportsGui: false,
    builtin: false,
  },
];

function setStoreCommands(commands: SlashCommandInfo[]) {
  (raysSessionStore as unknown as { setState: (p: Record<string, unknown>) => void }).setState({
    slashCommands: commands,
  });
}

afterEach(() => {
  setStoreCommands([]);
});

describe("SlashCommandMenu integration", () => {
  it("keeps Enter and arrow keys unchanged when closed in AgentPanel", () => {
    setStoreCommands(TEST_COMMANDS);
    const onSend = vi.fn();
    render(
      <AgentPanel
        messages={[]}
        connected={true}
        running={false}
        onSend={onSend}
      />
    );

    const textarea = screen.getByPlaceholderText("Ask RAYS agent...") as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: "hello world" } });

    const downEvt = new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true, cancelable: true });
    textarea.dispatchEvent(downEvt);
    expect(downEvt.defaultPrevented).toBe(false);

    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(onSend).toHaveBeenCalledTimes(1);
    expect(onSend).toHaveBeenCalledWith("hello world");
  });

  it("opens on '/', filters out CLI-only commands, navigates, and dismisses no-arg commands in AgentPanel", () => {
    setStoreCommands(TEST_COMMANDS);
    const onSend = vi.fn();
    render(
      <AgentPanel
        messages={[]}
        connected={true}
        running={false}
        onSend={onSend}
      />
    );

    const textarea = screen.getByPlaceholderText("Ask RAYS agent...") as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: "/" } });

    expect(screen.getByRole("listbox")).toBeInTheDocument();
    expect(screen.getByText("/doctor")).toBeInTheDocument();
    expect(screen.queryByText(/\/theme/)).not.toBeInTheDocument();

    // Navigate from /code (0) -> /chat (1) -> /mcp (2) -> /doctor (3)
    fireEvent.keyDown(textarea, { key: "ArrowDown" });
    fireEvent.keyDown(textarea, { key: "ArrowDown" });
    fireEvent.keyDown(textarea, { key: "ArrowDown" });

    // Accept /doctor (no-arg) -> sets value to /doctor and closes menu without submitting
    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(textarea.value).toBe("/doctor");
    expect(onSend).not.toHaveBeenCalled();
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();

    // Pressing Enter immediately again submits /doctor normally
    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(onSend).toHaveBeenCalledTimes(1);
    expect(onSend).toHaveBeenCalledWith("/doctor");
  });

  it("falls back to core built-ins and handles args commands + Escape in AgentChat", () => {
    setStoreCommands([]);
    const onSend = vi.fn();
    render(
      <AgentChat
        turns={[]}
        connected={true}
        running={false}
        onSend={onSend}
      />
    );

    const textarea = screen.getByPlaceholderText(
      "Ask anything, / for commands, @ for context…"
    ) as HTMLTextAreaElement;

    // Closed-menu Enter parity
    fireEvent.change(textarea, { target: { value: "/code build app" } });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(onSend).toHaveBeenCalledWith("/code build app", "code");

    // Open fallback menu
    fireEvent.change(textarea, { target: { value: "/" } });
    expect(screen.getByText("/code <task>")).toBeInTheDocument();
    expect(screen.getByText("/chat <question>")).toBeInTheDocument();
    expect(screen.getByText("/mcp")).toBeInTheDocument();

    // Escape closes the menu
    fireEvent.keyDown(textarea, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();

    // Typing /co re-opens and Enter inserts trailing space for hasArgs command
    fireEvent.change(textarea, { target: { value: "/co" } });
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(textarea.value).toBe("/code ");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });
});
