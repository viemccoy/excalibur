"""Spellbook and cast registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .config import SPELLBOOKS_DIR
from .manifest import load_manifest

ALWAYS_OPEN = {"adept"}


@dataclass
class CastInfo:
    spellbook: str
    name: str
    description: str
    path: Path


@dataclass
class SpellbookInfo:
    name: str
    description: str
    path: Path
    casts: dict[str, CastInfo] = field(default_factory=dict)


class SpellbookRegistry:
    """Scan grimoire/spellbooks/ and track open/available state."""

    def __init__(self) -> None:
        self.books: dict[str, SpellbookInfo] = {}
        self._scan()

    def _scan(self) -> None:
        for book_dir in sorted(SPELLBOOKS_DIR.iterdir()):
            manifest_path = book_dir / "spellbook.md"
            if not manifest_path.exists():
                continue
            data = load_manifest(manifest_path)
            book = SpellbookInfo(
                name=data.get("name", book_dir.name),
                description=data.get("description", ""),
                path=book_dir,
            )
            for cast_dir in sorted(book_dir.iterdir()):
                spell_path = cast_dir / "spell.md"
                if not spell_path.exists():
                    continue
                spell = load_manifest(spell_path)
                book.casts[spell.get("name", cast_dir.name)] = CastInfo(
                    spellbook=book.name,
                    name=spell.get("name", cast_dir.name),
                    description=spell.get("description", ""),
                    path=cast_dir,
                )
            self.books[book.name] = book

    def get_available_casts(self, open_spellbooks: set[str]) -> list[CastInfo]:
        """Return all casts from currently open spellbooks."""
        casts: list[CastInfo] = []
        for name in open_spellbooks | ALWAYS_OPEN:
            book = self.books.get(name)
            if book:
                casts.extend(book.casts.values())
        return casts

    def is_cast_available(self, spellbook: str, cast: str, open_spellbooks: set[str]) -> bool:
        if spellbook not in (open_spellbooks | ALWAYS_OPEN):
            return False
        book = self.books.get(spellbook)
        return book is not None and cast in book.casts

    def list_all(self) -> list[SpellbookInfo]:
        return list(self.books.values())
