"""Handlers for spirit memory file operations."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from ..config import SPIRITS_DIR
from ..dispatcher import CastResult, RunContext


def _memories_root(ctx: RunContext) -> Path:
    """Return the resolved memories directory for the current spirit."""
    return (SPIRITS_DIR / ctx.spirit_name / "memories").resolve()


def _safe_path(root: Path, relative: str) -> Path:
    """Resolve *relative* under *root* and reject traversal."""
    target = (root / relative).resolve()
    if not (target == root or str(target).startswith(str(root) + os.sep)):
        raise ValueError(f"Path escapes memories directory: {relative!r}")
    return target


# -- handlers ----------------------------------------------------------------


def handle_list_memory_files(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """List files in the spirit's memories directory."""
    root = _memories_root(ctx)
    if not root.is_dir():
        return CastResult(success=False, error="Memories directory does not exist.")

    sub = params.get("path", "")
    base = _safe_path(root, sub) if sub else root

    if not base.is_dir():
        return CastResult(success=False, error=f"Not a directory: {sub}")

    entries: list[dict[str, Any]] = []
    for root_dir, dirs, files in os.walk(base):
        root_path = Path(root_dir)
        for name in sorted(files):
            fp = root_path / name
            stat = fp.stat()
            entries.append({
                "path": str(fp.relative_to(root)),
                "size": stat.st_size,
                "mtime": stat.st_mtime,
            })
        dirs.sort()

    return CastResult(success=True, data=entries)


def handle_read_memory_file(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Read and return the content of a memory file."""
    path_str = params.get("path")
    if not path_str:
        return CastResult(success=False, error="Missing required parameter: path")

    root = _memories_root(ctx)
    target = _safe_path(root, path_str)

    if not target.is_file():
        return CastResult(success=False, error=f"File not found: {path_str}")

    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        content = target.read_bytes().decode("utf-8", errors="replace")

    return CastResult(success=True, data={"path": path_str, "content": content})


def handle_write_memory_file(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Create or replace a memory file."""
    path_str = params.get("path")
    content = params.get("content")
    if not path_str:
        return CastResult(success=False, error="Missing required parameter: path")
    if content is None:
        return CastResult(success=False, error="Missing required parameter: content")

    root = _memories_root(ctx)
    target = _safe_path(root, path_str)

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return CastResult(success=True, data={"path": path_str, "written": True})


def handle_move_memory_file(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Move a file within the spirit's memories directory."""
    source_str = params.get("source")
    dest_str = params.get("destination")
    if not source_str:
        return CastResult(success=False, error="Missing required parameter: source")
    if not dest_str:
        return CastResult(success=False, error="Missing required parameter: destination")

    root = _memories_root(ctx)
    src = _safe_path(root, source_str)
    dst = _safe_path(root, dest_str)

    if not src.exists():
        return CastResult(success=False, error=f"Source not found: {source_str}")
    if dst.exists():
        return CastResult(success=False, error=f"Destination already exists: {dest_str}")

    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return CastResult(success=True, data={"source": source_str, "destination": dest_str})


def handle_delete_memory_file(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Delete a memory file."""
    path_str = params.get("path")
    if not path_str:
        return CastResult(success=False, error="Missing required parameter: path")

    root = _memories_root(ctx)
    target = _safe_path(root, path_str)

    if not target.is_file():
        return CastResult(success=False, error=f"File not found: {path_str}")

    target.unlink()
    return CastResult(success=True, data={"path": path_str, "deleted": True})


def handle_search_memories(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Search text files in the memories directory for a query string."""
    query = params.get("query")
    if not query:
        return CastResult(success=False, error="Missing required parameter: query")

    root = _memories_root(ctx)
    if not root.is_dir():
        return CastResult(success=False, error="Memories directory does not exist.")

    matches: list[dict[str, Any]] = []
    for root_dir, _dirs, files in os.walk(root):
        root_path = Path(root_dir)
        for name in files:
            fp = root_path / name
            try:
                text = fp.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for line_num, line in enumerate(text.splitlines(), start=1):
                if query in line:
                    matches.append({
                        "path": str(fp.relative_to(root)),
                        "line": line_num,
                        "text": line.strip(),
                    })

    return CastResult(success=True, data={"query": query, "matches": matches})


# -- registration ------------------------------------------------------------


def register_all(dispatcher) -> None:  # noqa: ANN001
    book = "memory"
    dispatcher.register(book, "list_memory_files", handle_list_memory_files)
    dispatcher.register(book, "read_memory_file", handle_read_memory_file)
    dispatcher.register(book, "write_memory_file", handle_write_memory_file)
    dispatcher.register(book, "move_memory_file", handle_move_memory_file)
    dispatcher.register(book, "delete_memory_file", handle_delete_memory_file)
    dispatcher.register(book, "search_memories", handle_search_memories)
