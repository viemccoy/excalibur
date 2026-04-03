"""Read-only handlers for spirit ritual inspection."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..config import SPIRITS_DIR
from ..dispatcher import CastResult, RunContext
from ..manifest import load_manifest


def _rituals_root(ctx: RunContext) -> Path:
    """Return the resolved rituals directory for the current spirit."""
    return (SPIRITS_DIR / ctx.spirit_name / "rituals").resolve()


# -- handlers ----------------------------------------------------------------


def handle_list_rituals(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Scan the rituals directory and return metadata for each ritual."""
    root = _rituals_root(ctx)
    if not root.is_dir():
        return CastResult(success=False, error="Rituals directory does not exist.")

    rituals: list[dict[str, Any]] = []
    for path in sorted(root.iterdir()):
        if path.suffix != ".md":
            continue
        try:
            data = load_manifest(path)
        except Exception:
            continue

        rituals.append({
            "name": data.get("name", path.stem),
            "description": data.get("description", ""),
            "schedule": data.get("schedule", ""),
            "enabled": data.get("enabled", True),
        })

    return CastResult(success=True, data=rituals)


def handle_read_ritual(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Load and return the full content of a ritual markdown file."""
    name = params.get("name")
    if not name:
        return CastResult(success=False, error="Missing required parameter: name")

    # Reject path separators to prevent traversal
    if "/" in name or "\\" in name or ".." in name:
        raise ValueError(f"Invalid ritual name: {name!r}")

    root = _rituals_root(ctx)
    # Accept with or without .md suffix
    stem = name.removesuffix(".md")
    target = root / f"{stem}.md"

    if not target.is_file():
        return CastResult(success=False, error=f"Ritual not found: {name}")

    data = load_manifest(target)
    return CastResult(success=True, data=data)


# -- registration ------------------------------------------------------------


def register_all(dispatcher) -> None:  # noqa: ANN001
    book = "ritual"
    dispatcher.register(book, "list_rituals", handle_list_rituals)
    dispatcher.register(book, "read_ritual", handle_read_ritual)
