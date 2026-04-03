"""Ritual scheduler — runs rituals as background LLM conversations."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from .chargebook import ChargeTracker, load_chargebook
from .dispatcher import CastDispatcher, RunContext
from .ledger import DailyThread
from .llm import LLMClient
from .manifest import load_manifest
from .prompt import build_system_prompt, build_tool_definitions
from .spirit import Spirit
from .spellbook import SpellbookRegistry


class RitualScheduler:
    """Schedule and execute rituals as background LLM conversations."""

    def __init__(
        self,
        spirit: Spirit,
        registry: SpellbookRegistry,
        dispatcher: CastDispatcher,
        llm: LLMClient,
    ) -> None:
        self.spirit = spirit
        self.registry = registry
        self.dispatcher = dispatcher
        self.llm = llm
        self._scheduler = BackgroundScheduler()
        self._rituals: dict[str, dict] = {}

    def load_rituals(self) -> None:
        """Scan spirit's ritual directory and register enabled rituals."""
        ritual_dir = self.spirit.ritual_dir
        if not ritual_dir.exists():
            return

        for path in sorted(ritual_dir.glob("*.md")):
            data = load_manifest(path)
            name = data.get("name", path.stem)
            self._rituals[name] = data

            if not data.get("enabled", False):
                continue

            schedule = data.get("schedule", "")
            if not schedule:
                continue

            tz = data.get("timezone", self.spirit.timezone)
            trigger = CronTrigger.from_crontab(schedule, timezone=tz)
            self._scheduler.add_job(
                self._run_ritual,
                trigger=trigger,
                args=[name, data],
                id=f"ritual_{name}",
                name=f"ritual:{name}",
                replace_existing=True,
            )

    def start(self) -> None:
        self._scheduler.start()

    def stop(self) -> None:
        self._scheduler.shutdown(wait=False)

    def list_rituals(self) -> list[dict]:
        """Return summary of all loaded rituals."""
        result = []
        for name, data in self._rituals.items():
            result.append({
                "name": name,
                "enabled": data.get("enabled", False),
                "schedule": data.get("schedule", ""),
                "description": data.get("description", ""),
            })
        return result

    def _run_ritual(self, name: str, data: dict) -> None:
        """Execute a single ritual as a background LLM conversation."""
        thread = threading.Thread(
            target=self._ritual_thread,
            args=(name, data),
            daemon=True,
            name=f"ritual-{name}",
        )
        thread.start()

    def _ritual_thread(self, name: str, data: dict) -> None:
        """The actual ritual execution in a background thread."""
        ledger = DailyThread(self.spirit.name)
        ledger.log_checkpoint("ritual", f"Starting ritual: {name}")

        # Build charge tracker for this ritual run
        chargebook = load_chargebook()
        charge = ChargeTracker(
            starting_charge=data.get("starting_charge", 40),
            charge_cap=data.get("charge_cap", 80),
            emanation_charge=data.get("emanation_charge", 20),
            chargebook=chargebook,
        )

        # Determine open spellbooks for this ritual
        open_books = {"adept"}
        for book in data.get("open_spellbooks", []):
            open_books.add(book)
        for book in data.get("additional_spellbooks", []):
            open_books.add(book)

        # Build run context
        ctx = RunContext(
            spirit_name=self.spirit.name,
            charge=charge,
            ledger=ledger,
            registry=self.registry,
            open_spellbooks=open_books,
            llm_client=self.llm,
            ritual_context=True,
            depth=0,
            max_depth=self.spirit.max_subagent_depth,
        )

        # Build system prompt with ritual body as the task
        casts = self.registry.get_available_casts(open_books)
        system_prompt = build_system_prompt(
            spirit=self.spirit,
            open_spellbooks=open_books,
            available_casts=casts,
            charge=charge,
        )
        ritual_body = data.get("body", "")
        system_prompt += f"\n\n<ritual name=\"{name}\">\n{ritual_body}\n</ritual>"

        tools = build_tool_definitions(casts)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Execute the {name} ritual now."},
        ]

        # Run the LLM conversation loop
        timeout = data.get("timeout_minutes", 45) * 60
        max_rounds = 30
        retries = data.get("retry_attempts", 1)

        for attempt in range(retries + 1):
            try:
                self._ritual_loop(name, messages, tools, ctx, max_rounds)
                break
            except Exception as e:
                ledger.log_checkpoint("ritual", f"Ritual {name} attempt {attempt + 1} failed: {e}")
                if attempt < retries:
                    import time
                    backoff = data.get("retry_backoff_seconds", 30)
                    time.sleep(backoff)

        ledger.log_checkpoint("ritual", f"Ritual {name} completed. Charge: {charge.state()}")

    def _ritual_loop(
        self,
        name: str,
        messages: list[dict],
        tools: list[dict],
        ctx: RunContext,
        max_rounds: int,
    ) -> None:
        """Run the LLM conversation loop for a ritual."""
        for _ in range(max_rounds):
            resp = self.llm.chat(
                messages=messages,
                model=self.spirit.model,
                tools=tools if tools else None,
                reasoning_effort=self.spirit.reasoning_effort,
            )

            if not resp.tool_calls:
                if resp.content:
                    ctx.ledger.log_checkpoint("ritual", f"[{name}] {resp.content[:500]}")
                return

            # Process tool calls
            assistant_msg = {"role": "assistant", "content": resp.content}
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
                tool_name = tc["name"]
                params = tc.get("arguments", {})
                if "__" in tool_name:
                    spellbook, cast = tool_name.split("__", 1)
                    result = self.dispatcher.dispatch(spellbook, cast, params, ctx)
                    tool_result = {"success": result.success, "data": result.data, "error": result.error}
                else:
                    tool_result = {"success": False, "error": f"Invalid tool name: {tool_name}"}

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(tool_result, default=str),
                })
