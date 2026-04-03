"""Central cast dispatcher with charge enforcement."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .chargebook import ChargeTracker
from .ledger import DailyThread
from .spellbook import SpellbookRegistry


@dataclass
class CastResult:
    success: bool
    data: Any = None
    error: str | None = None


@dataclass
class RunContext:
    spirit_name: str
    charge: ChargeTracker
    ledger: DailyThread
    registry: SpellbookRegistry
    open_spellbooks: set[str]
    llm_client: Any = None
    working_manager: Any = None
    ritual_context: bool = False
    depth: int = 0
    max_depth: int = 2
    extra: dict = field(default_factory=dict)


HandlerFn = Callable[[dict[str, Any], RunContext], CastResult]


class CastDispatcher:
    """Route cast invocations to handlers with charge and spellbook checks."""

    def __init__(self) -> None:
        self._handlers: dict[tuple[str, str], HandlerFn] = {}

    def register(self, spellbook: str, cast: str, handler: HandlerFn) -> None:
        self._handlers[(spellbook, cast)] = handler

    def dispatch(
        self,
        spellbook: str,
        cast: str,
        params: dict[str, Any],
        ctx: RunContext,
    ) -> CastResult:
        # Check spellbook is open
        if spellbook not in (ctx.open_spellbooks | {"adept"}):
            return CastResult(success=False, error=f"Spellbook '{spellbook}' is not open.")

        # Check handler exists
        handler = self._handlers.get((spellbook, cast))
        if handler is None:
            return CastResult(success=False, error=f"No handler for {spellbook}/{cast}.")

        # Check and deduct charge
        charge_before = ctx.charge.current
        if not ctx.charge.can_afford(spellbook, cast):
            return CastResult(
                success=False,
                error=f"Insufficient charge for {spellbook}/{cast} (need {ctx.charge.cost_of(spellbook, cast)}, have {ctx.charge.current}).",
            )
        ctx.charge.spend(spellbook, cast)

        # Execute
        try:
            result = handler(params, ctx)
        except Exception as e:
            # Refund charge on handler error
            cost = ctx.charge.cost_of(spellbook, cast)
            ctx.charge.reclaim(cost)
            result = CastResult(success=False, error=str(e))

        # Log to daily thread
        ctx.ledger.log_cast(
            spellbook=spellbook,
            cast=cast,
            params=params,
            result={"success": result.success, "error": result.error} if not result.success else {"success": True},
            charge_before=charge_before,
            charge_after=ctx.charge.current,
            success=result.success,
        )

        return result
