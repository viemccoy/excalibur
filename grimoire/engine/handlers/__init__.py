"""Cast handler registration."""

from __future__ import annotations

from ..dispatcher import CastDispatcher


def register_all_handlers(dispatcher: CastDispatcher) -> None:
    """Register every handler module with the dispatcher."""
    from . import adept, artifact, corpus, media, memory, network, portal, questbook, ritual, web, working

    for mod in (adept, artifact, corpus, media, memory, network, portal, questbook, ritual, web, working):
        mod.register_all(dispatcher)
