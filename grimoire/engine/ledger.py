"""Daily thread JSONL ledger."""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import STATE_DIR, TIMEZONE


class DailyThread:
    """Append-only JSONL ledger at vessel/state/<spirit>/conversations/<date>.jsonl."""

    def __init__(self, spirit_name: str) -> None:
        self.spirit_name = spirit_name
        self._tz = ZoneInfo(TIMEZONE)
        self._lock = threading.Lock()
        self._base = STATE_DIR / spirit_name / "conversations"
        self._base.mkdir(parents=True, exist_ok=True)

    def _path(self) -> Path:
        today = datetime.now(self._tz).strftime("%Y-%m-%d")
        return self._base / f"{today}.jsonl"

    def _append(self, entry: dict) -> None:
        entry.setdefault("ts", datetime.now(self._tz).isoformat())
        with self._lock:
            with open(self._path(), "a") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def log_turn(self, role: str, content: str, metadata: dict | None = None) -> None:
        self._append({"type": "turn", "role": role, "content": content, **(metadata or {})})

    def log_cast(
        self,
        spellbook: str,
        cast: str,
        params: dict,
        result: dict,
        charge_before: int,
        charge_after: int,
        success: bool,
    ) -> None:
        self._append({
            "type": "cast",
            "spellbook": spellbook,
            "cast": cast,
            "params": params,
            "result": result,
            "charge_before": charge_before,
            "charge_after": charge_after,
            "success": success,
        })

    def log_checkpoint(self, source: str, message: str) -> None:
        self._append({"type": "checkpoint", "source": source, "message": message})

    def tail(self, n: int = 20) -> list[dict]:
        """Return the last *n* entries from today's ledger."""
        path = self._path()
        if not path.exists():
            return []
        lines = path.read_text().strip().splitlines()
        entries: list[dict] = []
        for line in lines[-n:]:
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return entries
