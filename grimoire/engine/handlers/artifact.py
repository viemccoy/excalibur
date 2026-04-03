"""Handlers for artifact CRUD operations."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from ..config import ARTIFACTS_DIR
from ..dispatcher import CastResult, RunContext

_ROOT = ARTIFACTS_DIR.resolve()


def _safe_path(relative: str) -> Path:
    """Resolve *relative* under the artifacts root and reject traversal."""
    target = (_ROOT / relative).resolve()
    if not (target == _ROOT or str(target).startswith(str(_ROOT) + os.sep)):
        raise ValueError(f"Path escapes artifacts directory: {relative!r}")
    return target


# -- handlers ----------------------------------------------------------------


def handle_list_artifacts(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Walk the artifacts directory and return a tree of files with sizes and mtimes."""
    sub = params.get("path", "")
    base = _safe_path(sub) if sub else _ROOT

    if not base.is_dir():
        return CastResult(success=False, error=f"Not a directory: {sub}")

    entries: list[dict[str, Any]] = []
    for root_dir, dirs, files in os.walk(base):
        root_path = Path(root_dir)
        for name in sorted(files):
            fp = root_path / name
            stat = fp.stat()
            entries.append({
                "path": str(fp.relative_to(_ROOT)),
                "size": stat.st_size,
                "mtime": stat.st_mtime,
            })
        dirs.sort()

    return CastResult(success=True, data=entries)


def handle_read_artifact(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Read and return the content of an artifact file."""
    path_str = params.get("path")
    if not path_str:
        return CastResult(success=False, error="Missing required parameter: path")

    target = _safe_path(path_str)
    if not target.is_file():
        return CastResult(success=False, error=f"File not found: {path_str}")

    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        content = target.read_bytes().decode("utf-8", errors="replace")

    return CastResult(success=True, data={"path": path_str, "content": content})


def handle_create_artifact(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Write a new artifact file. Refuses to overwrite an existing file."""
    path_str = params.get("path")
    content = params.get("content")
    if not path_str:
        return CastResult(success=False, error="Missing required parameter: path")
    if content is None:
        return CastResult(success=False, error="Missing required parameter: content")

    target = _safe_path(path_str)
    if target.exists():
        return CastResult(success=False, error=f"File already exists: {path_str}")

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return CastResult(success=True, data={"path": path_str, "created": True})


def handle_edit_artifact(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Overwrite an existing artifact file. Refuses if it does not exist."""
    path_str = params.get("path")
    content = params.get("content")
    if not path_str:
        return CastResult(success=False, error="Missing required parameter: path")
    if content is None:
        return CastResult(success=False, error="Missing required parameter: content")

    target = _safe_path(path_str)
    if not target.is_file():
        return CastResult(success=False, error=f"File not found: {path_str}")

    target.write_text(content, encoding="utf-8")
    return CastResult(success=True, data={"path": path_str, "edited": True})


def handle_create_artifact_folder(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Create a subdirectory inside the artifacts tree."""
    path_str = params.get("path")
    if not path_str:
        return CastResult(success=False, error="Missing required parameter: path")

    target = _safe_path(path_str)
    if target.exists():
        return CastResult(success=False, error=f"Path already exists: {path_str}")

    target.mkdir(parents=True, exist_ok=True)
    return CastResult(success=True, data={"path": path_str, "created": True})


def handle_move_artifact(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Move a file within the artifacts directory."""
    source_str = params.get("source")
    dest_str = params.get("destination")
    if not source_str:
        return CastResult(success=False, error="Missing required parameter: source")
    if not dest_str:
        return CastResult(success=False, error="Missing required parameter: destination")

    src = _safe_path(source_str)
    dst = _safe_path(dest_str)

    if not src.exists():
        return CastResult(success=False, error=f"Source not found: {source_str}")
    if dst.exists():
        return CastResult(success=False, error=f"Destination already exists: {dest_str}")

    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return CastResult(success=True, data={"source": source_str, "destination": dest_str})


def handle_archive_artifact(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Move an artifact to artifacts/archive/ preserving its relative structure."""
    path_str = params.get("path")
    if not path_str:
        return CastResult(success=False, error="Missing required parameter: path")

    src = _safe_path(path_str)
    if not src.is_file():
        return CastResult(success=False, error=f"File not found: {path_str}")

    relative = src.relative_to(_ROOT)
    archive_dest = _ROOT / "archive" / relative
    if archive_dest.exists():
        return CastResult(success=False, error=f"Archive destination already exists: archive/{relative}")

    archive_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(archive_dest))
    return CastResult(
        success=True,
        data={"source": path_str, "archived_to": str(Path("archive") / relative)},
    )


def handle_search_artifacts(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Search text files in the artifacts tree for a query string."""
    query = params.get("query")
    if not query:
        return CastResult(success=False, error="Missing required parameter: query")

    TEXT_SUFFIXES = {
        ".txt", ".md", ".json", ".yaml", ".yml", ".toml", ".csv",
        ".py", ".js", ".ts", ".html", ".css", ".sh", ".xml", ".rst",
        ".cfg", ".ini", ".log", ".env",
    }
    matches: list[dict[str, Any]] = []

    for root_dir, _dirs, files in os.walk(_ROOT):
        root_path = Path(root_dir)
        for name in files:
            fp = root_path / name
            if fp.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                text = fp.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for line_num, line in enumerate(text.splitlines(), start=1):
                if query in line:
                    matches.append({
                        "path": str(fp.relative_to(_ROOT)),
                        "line": line_num,
                        "text": line.strip(),
                    })

    return CastResult(success=True, data={"query": query, "matches": matches})


# -- registration ------------------------------------------------------------


def register_all(dispatcher) -> None:  # noqa: ANN001
    book = "artifact"
    dispatcher.register(book, "list_artifacts", handle_list_artifacts)
    dispatcher.register(book, "read_artifact", handle_read_artifact)
    dispatcher.register(book, "create_artifact", handle_create_artifact)
    dispatcher.register(book, "edit_artifact", handle_edit_artifact)
    dispatcher.register(book, "create_artifact_folder", handle_create_artifact_folder)
    dispatcher.register(book, "move_artifact", handle_move_artifact)
    dispatcher.register(book, "archive_artifact", handle_archive_artifact)
    dispatcher.register(book, "search_artifacts", handle_search_artifacts)
