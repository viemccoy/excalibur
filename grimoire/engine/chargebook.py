"""Chargebook parser and per-run charge tracker."""

from __future__ import annotations

import re
from pathlib import Path

from .config import CHARGEBOOK_PATH

_SECTION_RE = re.compile(r"^##\s+Spellbook:\s+`(\w+)`", re.MULTILINE)
_ROW_RE = re.compile(r"^\|\s*`(\w+)`\s*\|\s*`?(\d+)`?\s*\|", re.MULTILINE)


def load_chargebook(path: Path | None = None) -> dict[str, dict[str, int]]:
    """Parse ``chargebook.md`` into ``{spellbook: {cast: cost}}``."""
    text = (path or CHARGEBOOK_PATH).read_text()
    result: dict[str, dict[str, int]] = {}
    sections = _SECTION_RE.split(text)
    # sections alternates: preamble, name, body, name, body, ...
    for i in range(1, len(sections), 2):
        book_name = sections[i]
        body = sections[i + 1] if i + 1 < len(sections) else ""
        costs: dict[str, int] = {}
        for m in _ROW_RE.finditer(body):
            costs[m.group(1)] = int(m.group(2))
        result[book_name] = costs
    return result


class ChargeTracker:
    """Track charge for a single run."""

    def __init__(
        self,
        starting_charge: int,
        charge_cap: int,
        emanation_charge: int,
        chargebook: dict[str, dict[str, int]],
    ) -> None:
        self.current = starting_charge
        self.cap = charge_cap
        self.emanation_default = emanation_charge
        self._book = chargebook
        self.total_spent = 0

    def cost_of(self, spellbook: str, cast: str) -> int:
        return self._book.get(spellbook, {}).get(cast, 0)

    def can_afford(self, spellbook: str, cast: str) -> bool:
        return self.current >= self.cost_of(spellbook, cast)

    def spend(self, spellbook: str, cast: str) -> bool:
        """Deduct cast cost. Return False if insufficient charge."""
        cost = self.cost_of(spellbook, cast)
        if self.current < cost:
            return False
        self.current -= cost
        self.total_spent += cost
        return True

    def allocate_emanation(self, amount: int | None = None) -> int:
        """Carve charge for a child emanation. Returns actual allocation."""
        amt = min(amount or self.emanation_default, self.current)
        self.current -= amt
        self.total_spent += amt
        return amt

    def reclaim(self, amount: int) -> int:
        """Reclaim charge (ritual-gated). Returns actual reclaimed amount."""
        space = self.cap - self.current
        actual = min(amount, space)
        self.current += actual
        return actual

    def state(self) -> dict:
        return {
            "current": self.current,
            "cap": self.cap,
            "total_spent": self.total_spent,
        }
