"""Handlers for the adept spellbook -- the universal always-open spellbook."""

from __future__ import annotations

import logging
from typing import Any

from ..chargebook import ChargeTracker
from ..dispatcher import CastDispatcher, CastResult, RunContext

logger = logging.getLogger(__name__)

SPELLBOOK = "adept"


# ---------------------------------------------------------------------------
# Spellbook management
# ---------------------------------------------------------------------------


def handle_list_spellbooks(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Return every registered spellbook with its open/available/closed status."""
    entries = []
    for book in ctx.registry.list_all():
        if book.name in ctx.open_spellbooks or book.name == SPELLBOOK:
            status = "open"
        elif book.name in {b.name for b in ctx.registry.list_all()}:
            status = "available"
        else:
            status = "closed"
        entries.append({
            "name": book.name,
            "description": book.description,
            "status": status,
            "casts": list(book.casts.keys()),
        })
    return CastResult(success=True, data=entries)


def handle_open_spellbook(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Add a spellbook to the current run's open set if it is available."""
    name = params.get("name", "")
    if not name:
        return CastResult(success=False, error="Missing required parameter 'name'.")

    if name not in ctx.registry.books:
        return CastResult(
            success=False,
            error=f"Spellbook '{name}' is not in available_spellbooks.",
        )

    if name in ctx.open_spellbooks:
        return CastResult(success=True, data={"already_open": True, "name": name})

    ctx.open_spellbooks.add(name)
    logger.info("Opened spellbook %s for spirit %s", name, ctx.spirit_name)
    return CastResult(success=True, data={"opened": True, "name": name})


# ---------------------------------------------------------------------------
# Activity control
# ---------------------------------------------------------------------------


def handle_halt_activity(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Stop active workings via the working manager."""
    if ctx.working_manager is None:
        return CastResult(success=False, error="No working_manager configured.")

    reason = params.get("reason", "halt requested")
    stopped = ctx.working_manager.halt_all(reason=reason)
    logger.info("Halted %d workings: %s", len(stopped) if stopped else 0, reason)
    return CastResult(
        success=True,
        data={"halted": stopped if stopped else [], "reason": reason},
    )


# ---------------------------------------------------------------------------
# Charge management
# ---------------------------------------------------------------------------


def handle_reclaim_charge(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Reclaim charge. Only permitted during ritual runs."""
    if not ctx.ritual_context:
        return CastResult(
            success=False,
            error="reclaim_charge is only allowed during ritual runs.",
        )

    amount = params.get("amount", 0)
    if amount <= 0:
        return CastResult(success=False, error="Amount must be a positive integer.")

    reclaimed = ctx.charge.reclaim(amount)
    return CastResult(
        success=True,
        data={"requested": amount, "reclaimed": reclaimed, "current_charge": ctx.charge.current},
    )


# ---------------------------------------------------------------------------
# Communication
# ---------------------------------------------------------------------------


def handle_relay_to_summoner(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Log a relay intent and surface the message.

    For terminal transport this is a no-op beyond returning the message;
    other transports would forward it externally.
    """
    message = params.get("message", "")
    if not message:
        return CastResult(success=False, error="Missing required parameter 'message'.")

    logger.info("Relay to summoner from %s: %s", ctx.spirit_name, message)
    return CastResult(success=True, data={"relayed": message})


def handle_send_signal(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Fail closed: no Signal transport is configured."""
    return CastResult(
        success=False,
        error="Signal transport is not configured. Cannot send signal.",
    )


def handle_send_user_update(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Print a brief status update and record it in the ledger."""
    status = params.get("status", "")
    if not status:
        return CastResult(success=False, error="Missing required parameter 'status'.")

    ctx.ledger.log_checkpoint(source=ctx.spirit_name, message=status)
    logger.info("[%s] status: %s", ctx.spirit_name, status)
    return CastResult(success=True, data={"status": status})


# ---------------------------------------------------------------------------
# Emanations (sub-runs)
# ---------------------------------------------------------------------------


def _build_child_charge(ctx: RunContext, allocated: int) -> ChargeTracker:
    """Construct a ChargeTracker scoped to a child emanation."""
    return ChargeTracker(
        starting_charge=allocated,
        charge_cap=allocated,
        emanation_charge=min(allocated // 3, 20),
        chargebook=ctx.charge._book,
    )


def handle_codex_emanation(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Launch a coding-specialised sub-run."""
    if ctx.depth >= ctx.max_depth:
        return CastResult(success=False, error="Max emanation depth reached.")

    task = params.get("task", "")
    if not task:
        return CastResult(success=False, error="Missing required parameter 'task'.")

    model = params.get("model", "gpt-5.4")
    charge_amount = params.get("charge", ctx.charge.emanation_default)
    allocated = ctx.charge.allocate_emanation(charge_amount)
    if allocated <= 0:
        return CastResult(success=False, error="Could not allocate charge for emanation.")

    child_charge = _build_child_charge(ctx, allocated)

    messages = [
        {"role": "system", "content": f"You are a focused emanation of {ctx.spirit_name}. Task: {task}"},
        {"role": "user", "content": task},
    ]

    result = ctx.llm_client.chat(messages=messages, model=model, reasoning_effort="medium")
    return CastResult(
        success=True,
        data={
            "response": result.content,
            "usage": result.usage,
            "charge_allocated": allocated,
            "charge_remaining": child_charge.current,
        },
    )


def handle_echo_emanation(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Launch N same-model sub-runs serially."""
    if ctx.depth >= ctx.max_depth:
        return CastResult(success=False, error="Max emanation depth reached.")

    task = params.get("task", "")
    if not task:
        return CastResult(success=False, error="Missing required parameter 'task'.")

    n = params.get("n", 2)
    if n < 1:
        return CastResult(success=False, error="Parameter 'n' must be at least 1.")

    model = params.get("model", "gpt-5.4")
    per_charge = params.get("charge_per", ctx.charge.emanation_default)

    results = []
    for i in range(n):
        allocated = ctx.charge.allocate_emanation(per_charge)
        if allocated <= 0:
            results.append({"index": i, "error": "Insufficient charge for this iteration."})
            break

        child_charge = _build_child_charge(ctx, allocated)

        messages = [
            {"role": "system", "content": f"You are a focused emanation of {ctx.spirit_name}. Task: {task}"},
            {"role": "user", "content": task},
        ]

        resp = ctx.llm_client.chat(messages=messages, model=model)
        results.append({
            "index": i,
            "response": resp.content,
            "usage": resp.usage,
            "charge_allocated": allocated,
            "charge_remaining": child_charge.current,
        })

    return CastResult(success=True, data={"runs": results, "completed": len(results)})


def handle_genius_emanation(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Launch a single sub-run with elevated reasoning effort."""
    if ctx.depth >= ctx.max_depth:
        return CastResult(success=False, error="Max emanation depth reached.")

    task = params.get("task", "")
    if not task:
        return CastResult(success=False, error="Missing required parameter 'task'.")

    model = params.get("model", "gpt-5.4")
    charge_amount = params.get("charge", ctx.charge.emanation_default)
    allocated = ctx.charge.allocate_emanation(charge_amount)
    if allocated <= 0:
        return CastResult(success=False, error="Could not allocate charge for emanation.")

    child_charge = _build_child_charge(ctx, allocated)

    messages = [
        {"role": "system", "content": f"You are a focused emanation of {ctx.spirit_name}. Task: {task}"},
        {"role": "user", "content": task},
    ]

    result = ctx.llm_client.chat(messages=messages, model=model, reasoning_effort="high")
    return CastResult(
        success=True,
        data={
            "response": result.content,
            "usage": result.usage,
            "charge_allocated": allocated,
            "charge_remaining": child_charge.current,
        },
    )


def handle_kimi_emanation(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Fail closed: alternate provider is not configured."""
    return CastResult(
        success=False,
        error="Alternate provider (kimi) is not configured. Cannot launch kimi emanation.",
    )


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register_all(dispatcher: CastDispatcher) -> None:
    """Register every adept handler on the given dispatcher."""
    _handlers: list[tuple[str, Any]] = [
        ("list_spellbooks", handle_list_spellbooks),
        ("open_spellbook", handle_open_spellbook),
        ("halt_activity", handle_halt_activity),
        ("reclaim_charge", handle_reclaim_charge),
        ("relay_to_summoner", handle_relay_to_summoner),
        ("send_signal", handle_send_signal),
        ("send_user_update", handle_send_user_update),
        ("codex_emanation", handle_codex_emanation),
        ("echo_emanation", handle_echo_emanation),
        ("genius_emanation", handle_genius_emanation),
        ("kimi_emanation", handle_kimi_emanation),
    ]
    for cast_name, handler in _handlers:
        dispatcher.register(SPELLBOOK, cast_name, handler)
