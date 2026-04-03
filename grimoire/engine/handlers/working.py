"""Background working management handlers."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from ..config import TIMEZONE
from ..dispatcher import CastResult, RunContext


class WorkingManager:
    """In-memory tracker for background workings.

    Workings are queued and tracked here; actual async execution requires
    the full event loop which is not yet wired up.
    """

    def __init__(self) -> None:
        self._workings: dict[str, dict[str, Any]] = {}
        self._tz = ZoneInfo(TIMEZONE)

    def _now(self) -> str:
        return datetime.now(self._tz).isoformat()

    def start(self, name: str, task_prompt: str) -> dict[str, Any]:
        entry = {
            "status": "queued",
            "task": task_prompt,
            "checkpoints": [],
            "created": self._now(),
        }
        self._workings[name] = entry
        return entry

    def stop(self, name: str) -> dict[str, Any] | None:
        entry = self._workings.get(name)
        if entry is None:
            return None
        entry["status"] = "cancelled"
        return entry

    def inspect(self, name: str) -> dict[str, Any] | None:
        return self._workings.get(name)

    def list_all(self) -> dict[str, dict[str, Any]]:
        return dict(self._workings)

    def checkpoint(self, name: str, message: str) -> bool:
        entry = self._workings.get(name)
        if entry is None:
            return False
        entry["checkpoints"].append({
            "message": message,
            "ts": self._now(),
        })
        return True


# ---------------------------------------------------------------------------
# Cast handlers
# ---------------------------------------------------------------------------


def handle_begin_working(params: dict[str, Any], ctx: RunContext) -> CastResult:
    name = params.get("name")
    task_prompt = params.get("task_prompt")
    if not name or not task_prompt:
        return CastResult(success=False, error="'name' and 'task_prompt' are required.")

    mgr = ctx.working_manager
    if mgr is None:
        return CastResult(success=False, error="WorkingManager not initialised on context.")

    if mgr.inspect(name) is not None:
        return CastResult(success=False, error=f"Working '{name}' already exists.")

    entry = mgr.start(name, task_prompt)
    ctx.ledger.log_checkpoint("working", f"Began working '{name}': {task_prompt}")
    return CastResult(success=True, data={
        "name": name,
        "description": params.get("description", ""),
        "charge": params.get("charge"),
        **entry,
    })


def handle_cease_working(params: dict[str, Any], ctx: RunContext) -> CastResult:
    name = params.get("name")
    if not name:
        return CastResult(success=False, error="'name' is required.")

    mgr = ctx.working_manager
    if mgr is None:
        return CastResult(success=False, error="WorkingManager not initialised on context.")

    entry = mgr.stop(name)
    if entry is None:
        return CastResult(success=False, error=f"Working '{name}' not found.")

    ctx.ledger.log_checkpoint("working", f"Ceased working '{name}'")
    return CastResult(success=True, data={"name": name, **entry})


def handle_inspect_working(params: dict[str, Any], ctx: RunContext) -> CastResult:
    name = params.get("name")
    if not name:
        return CastResult(success=False, error="'name' is required.")

    mgr = ctx.working_manager
    if mgr is None:
        return CastResult(success=False, error="WorkingManager not initialised on context.")

    entry = mgr.inspect(name)
    if entry is None:
        return CastResult(success=False, error=f"Working '{name}' not found.")

    return CastResult(success=True, data={"name": name, **entry})


def handle_list_workings(params: dict[str, Any], ctx: RunContext) -> CastResult:
    mgr = ctx.working_manager
    if mgr is None:
        return CastResult(success=False, error="WorkingManager not initialised on context.")

    return CastResult(success=True, data=mgr.list_all())


def handle_record_checkpoint(params: dict[str, Any], ctx: RunContext) -> CastResult:
    message = params.get("message")
    if not message:
        return CastResult(success=False, error="'message' is required.")

    mgr = ctx.working_manager

    # Try to append to the active working if one is tracked on the context.
    active_name = ctx.extra.get("active_working")
    if mgr and active_name:
        mgr.checkpoint(active_name, message)

    # Always log to the ledger regardless.
    ctx.ledger.log_checkpoint("checkpoint", message)
    return CastResult(success=True, data={"message": message, "working": active_name})


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register_all(dispatcher) -> None:  # noqa: ANN001
    dispatcher.register("working", "begin_working", handle_begin_working)
    dispatcher.register("working", "cease_working", handle_cease_working)
    dispatcher.register("working", "inspect_working", handle_inspect_working)
    dispatcher.register("working", "list_workings", handle_list_workings)
    dispatcher.register("working", "record_checkpoint", handle_record_checkpoint)
