"""Spirit identity and cornerstone loader."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .config import SPIRITS_DIR
from .manifest import load_manifest


@dataclass
class Spirit:
    name: str
    model: str
    reasoning_effort: str
    cornerstone_text: str
    memory_dir: Path
    ritual_dir: Path
    available_spellbooks: list[str]
    timezone: str
    starting_charge: int
    charge_cap: int
    emanation_charge: int
    max_subagent_depth: int
    transport: str = "terminal"
    extra: dict = field(default_factory=dict)


def load_spirit(name: str) -> Spirit:
    """Load a spirit from ``spirits/<name>/``."""
    base = SPIRITS_DIR / name
    identity = load_manifest(base / "identity.md")
    cornerstone_path = base / "cornerstone.md"
    cornerstone_text = cornerstone_path.read_text() if cornerstone_path.exists() else ""

    return Spirit(
        name=identity.get("name", name),
        model=identity.get("model", "gpt-5.4"),
        reasoning_effort=identity.get("reasoning_effort", "light"),
        cornerstone_text=cornerstone_text,
        memory_dir=base / identity.get("memory_dir", f"spirits/{name}/memories").split("/")[-1]
        if "/" not in identity.get("memory_dir", "memories")
        else SPIRITS_DIR.parent / identity["memory_dir"],
        ritual_dir=base / identity.get("ritual_dir", f"spirits/{name}/rituals").split("/")[-1]
        if "/" not in identity.get("ritual_dir", "rituals")
        else SPIRITS_DIR.parent / identity["ritual_dir"],
        available_spellbooks=identity.get("available_spellbooks", []),
        timezone=identity.get("timezone", "America/Los_Angeles"),
        starting_charge=identity.get("starting_charge", 120),
        charge_cap=identity.get("charge_cap", 120),
        emanation_charge=identity.get("emanation_charge", 20),
        max_subagent_depth=identity.get("max_subagent_depth", 2),
        transport=identity.get("transport", "terminal"),
        extra=identity,
    )
