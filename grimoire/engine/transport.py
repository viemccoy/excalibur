"""Terminal chat transport — the summoner's foreground thread."""

from __future__ import annotations

import json
import sys
from typing import Any

from .chargebook import ChargeTracker
from .dispatcher import CastDispatcher, RunContext
from .ledger import DailyThread
from .prompt import build_system_prompt, build_tool_definitions
from .llm import LLMClient, LLMResponse
from .spirit import Spirit
from .spellbook import SpellbookRegistry


class TerminalTransport:
    """Interactive terminal conversation loop."""

    def __init__(
        self,
        spirit: Spirit,
        registry: SpellbookRegistry,
        charge: ChargeTracker,
        ledger: DailyThread,
        llm: LLMClient,
        dispatcher: CastDispatcher,
        ctx: RunContext,
    ) -> None:
        self.spirit = spirit
        self.registry = registry
        self.charge = charge
        self.ledger = ledger
        self.llm = llm
        self.dispatcher = dispatcher
        self.ctx = ctx
        self.history: list[dict[str, Any]] = []

    def run(self) -> None:
        """Main conversation loop."""
        self._banner()
        while True:
            try:
                user_input = input("\nsummoner> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n\nFarewell.")
                break

            if not user_input:
                continue

            # Built-in slash commands
            if user_input.startswith("/"):
                if self._handle_slash(user_input):
                    continue

            # Log inbound turn
            self.ledger.log_turn("summoner", user_input)

            # Build prompt and tools from current state
            casts = self.registry.get_available_casts(self.ctx.open_spellbooks)
            long_term = self._load_memory("long-term.md")
            window = self._load_window_memory()
            tail = self._format_tail()

            system_prompt = build_system_prompt(
                spirit=self.spirit,
                open_spellbooks=self.ctx.open_spellbooks,
                available_casts=casts,
                charge=self.charge,
                long_term_memory=long_term,
                window_memory=window,
                daily_tail=tail,
            )
            tools = build_tool_definitions(casts)

            # Maintain conversation history
            self.history.append({"role": "user", "content": user_input})
            messages = [{"role": "system", "content": system_prompt}] + self._trimmed_history()

            # LLM call loop (may involve multiple tool-call rounds)
            response = self._llm_loop(messages, tools)
            if response:
                print(f"\n{self.spirit.name}> {response}")
                self.ledger.log_turn("spirit", response)
                self.history.append({"role": "assistant", "content": response})

    def _llm_loop(self, messages: list[dict], tools: list[dict]) -> str | None:
        """Call LLM, process tool calls, repeat until we get a text response."""
        max_rounds = 20
        for _ in range(max_rounds):
            resp = self.llm.chat(
                messages=messages,
                model=self.spirit.model,
                tools=tools if tools else None,
                reasoning_effort=self.spirit.reasoning_effort,
            )

            # If no tool calls, return the text content
            if not resp.tool_calls:
                return resp.content

            # Process each tool call
            assistant_msg: dict[str, Any] = {"role": "assistant", "content": resp.content}
            if resp.tool_calls:
                assistant_msg["tool_calls"] = [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": json.dumps(tc["arguments"])},
                    }
                    for tc in resp.tool_calls
                ]
            messages.append(assistant_msg)

            for tc in resp.tool_calls:
                result = self._execute_tool_call(tc)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result, default=str),
                })

        return "[Max tool-call rounds reached]"

    def _execute_tool_call(self, tc: dict) -> dict:
        """Parse tool name into spellbook/cast and dispatch."""
        name = tc["name"]
        params = tc.get("arguments", {})

        # Tool names are formatted as spellbook__cast
        if "__" not in name:
            return {"success": False, "error": f"Invalid tool name format: {name}"}

        spellbook, cast = name.split("__", 1)
        print(f"  [{spellbook}/{cast}]", end="", flush=True)

        result = self.dispatcher.dispatch(spellbook, cast, params, self.ctx)

        status = " ok" if result.success else f" failed: {result.error}"
        print(status)

        if result.success:
            return {"success": True, "data": result.data}
        return {"success": False, "error": result.error}

    def _handle_slash(self, cmd: str) -> bool:
        """Handle built-in slash commands. Return True if handled."""
        parts = cmd.split()
        verb = parts[0].lower()

        if verb in ("/quit", "/exit"):
            print("\nFarewell.")
            sys.exit(0)

        if verb == "/charge":
            cs = self.charge.state()
            print(f"  Charge: {cs['current']} / {cs['cap']}  (spent: {cs['total_spent']})")
            return True

        if verb == "/spellbooks":
            for book in self.registry.list_all():
                if book.name in self.ctx.open_spellbooks or book.name == "adept":
                    tag = "open"
                elif book.name in self.spirit.available_spellbooks:
                    tag = "available"
                else:
                    tag = "closed"
                print(f"  {book.name}: {tag} ({len(book.casts)} casts)")
            return True

        if verb == "/workings":
            wm = self.ctx.working_manager
            if wm is None:
                print("  No working manager available.")
                return True
            workings = wm.list_all()
            if not workings:
                print("  No active workings.")
            for w in workings:
                print(f"  {w['name']}: {w['status']}")
            return True

        # Not a built-in command, pass to LLM
        return False

    def _banner(self) -> None:
        cs = self.charge.state()
        print(f"""
╔══════════════════════════════════════════╗
║  {self.spirit.name.upper():^38}  ║
║  model: {self.spirit.model:<30}  ║
║  charge: {cs['current']}/{cs['cap']:<29}  ║
║  transport: terminal                     ║
╚══════════════════════════════════════════╝

Type /quit to exit, /charge for charge, /spellbooks to list.
""")

    def _load_memory(self, filename: str) -> str:
        path = self.spirit.memory_dir / filename
        if path.exists():
            return path.read_text()
        return ""

    def _load_window_memory(self) -> str:
        window_dir = self.spirit.memory_dir / "window"
        if not window_dir.exists():
            return ""
        parts = []
        for f in sorted(window_dir.glob("*.md")):
            if f.name == "README.md":
                continue
            parts.append(f.read_text().strip())
        return "\n---\n".join(parts)

    def _format_tail(self) -> str:
        entries = self.ledger.tail(10)
        lines = []
        for e in entries:
            if e.get("type") == "turn":
                lines.append(f"[{e.get('role', '?')}] {e.get('content', '')[:200]}")
            elif e.get("type") == "cast":
                lines.append(f"[cast] {e.get('spellbook', '')}/{e.get('cast', '')} -> {'ok' if e.get('success') else 'fail'}")
            elif e.get("type") == "checkpoint":
                lines.append(f"[checkpoint] {e.get('source', '')}: {e.get('message', '')[:200]}")
        return "\n".join(lines)

    def _trimmed_history(self, max_turns: int = 40) -> list[dict]:
        """Keep a rolling window of conversation history."""
        if len(self.history) > max_turns:
            return self.history[-max_turns:]
        return list(self.history)
