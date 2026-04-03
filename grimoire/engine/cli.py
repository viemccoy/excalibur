"""Excalibur CLI entry point."""

from __future__ import annotations

import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description="Excalibur hyperobject runtime")
    parser.add_argument("--spirit", default="lapis", help="Spirit to summon (default: lapis)")
    parser.add_argument("--no-rituals", action="store_true", help="Skip ritual scheduling")
    args = parser.parse_args()

    # Lazy imports so missing deps fail with a clear message
    try:
        from .config import require_env
        from .chargebook import ChargeTracker, load_chargebook
        from .dispatcher import CastDispatcher, RunContext
        from .handlers import register_all_handlers
        from .ledger import DailyThread
        from .llm import LLMClient
        from .ritual import RitualScheduler
        from .spirit import load_spirit
        from .spellbook import SpellbookRegistry
    except ImportError as e:
        print(f"Missing dependency: {e}", file=sys.stderr)
        print("Run: pip install -e grimoire/engine/", file=sys.stderr)
        sys.exit(1)

    # Fail closed on missing API key
    try:
        require_env("OPENAI_API_KEY")
    except EnvironmentError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    # Load spirit
    spirit = load_spirit(args.spirit)

    # Load spellbook registry
    registry = SpellbookRegistry()

    # Load chargebook and create charge tracker
    chargebook = load_chargebook()
    charge = ChargeTracker(
        starting_charge=spirit.starting_charge,
        charge_cap=spirit.charge_cap,
        emanation_charge=spirit.emanation_charge,
        chargebook=chargebook,
    )

    # Initialize daily thread ledger
    ledger = DailyThread(spirit.name)

    # Initialize LLM client
    llm = LLMClient()

    # Initialize cast dispatcher and register all handlers
    dispatcher = CastDispatcher()
    register_all_handlers(dispatcher)

    # Open all available spellbooks (summoner preference: all open)
    open_spellbooks = {"adept"} | set(spirit.available_spellbooks)

    # Build run context
    from .handlers.working import WorkingManager

    working_manager = WorkingManager()
    ctx = RunContext(
        spirit_name=spirit.name,
        charge=charge,
        ledger=ledger,
        registry=registry,
        open_spellbooks=open_spellbooks,
        llm_client=llm,
        working_manager=working_manager,
        depth=0,
        max_depth=spirit.max_subagent_depth,
    )

    # Start ritual scheduler
    ritual_scheduler = None
    if not args.no_rituals:
        ritual_scheduler = RitualScheduler(
            spirit=spirit,
            registry=registry,
            dispatcher=dispatcher,
            llm=llm,
        )
        ritual_scheduler.load_rituals()
        ritual_scheduler.start()
        rituals = ritual_scheduler.list_rituals()
        enabled = [r for r in rituals if r["enabled"]]
        if enabled:
            print(f"Rituals scheduled: {', '.join(r['name'] for r in enabled)}")

    # Start terminal transport
    from .transport import TerminalTransport

    transport = TerminalTransport(
        spirit=spirit,
        registry=registry,
        charge=charge,
        ledger=ledger,
        llm=llm,
        dispatcher=dispatcher,
        ctx=ctx,
    )

    try:
        transport.run()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        if ritual_scheduler:
            ritual_scheduler.stop()


if __name__ == "__main__":
    main()
