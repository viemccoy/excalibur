"""Project configuration and path resolution."""

from __future__ import annotations

import os
from pathlib import Path

TIMEZONE = "America/Los_Angeles"


def find_project_root(start: Path | None = None) -> Path:
    """Walk up from *start* until we find chargebook.md."""
    cur = (start or Path(__file__)).resolve()
    while cur != cur.parent:
        if (cur / "chargebook.md").exists():
            return cur
        cur = cur.parent
    raise FileNotFoundError("Cannot locate project root (no chargebook.md found)")


ROOT = find_project_root()

SPIRITS_DIR = ROOT / "spirits"
ARTIFACTS_DIR = ROOT / "artifacts"
QUESTBOOK_DIR = ROOT / "questbook"
GRIMOIRE_DIR = ROOT / "grimoire"
SPELLBOOKS_DIR = GRIMOIRE_DIR / "spellbooks"
VESSEL_DIR = ROOT / "vessel"
STATE_DIR = VESSEL_DIR / "state"
PORTALS_DIR = GRIMOIRE_DIR / "portals"
CHARGEBOOK_PATH = ROOT / "chargebook.md"


def require_env(name: str) -> str:
    """Return an env var or raise with a clear message. Fail closed."""
    val = os.environ.get(name)
    if not val:
        raise EnvironmentError(f"Required environment variable {name!r} is not set.")
    return val


def optional_env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)
