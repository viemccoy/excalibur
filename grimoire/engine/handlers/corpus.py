"""Read-only corpus access handlers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..config import optional_env
from ..dispatcher import CastResult, RunContext


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _corpus_root() -> Path | None:
    """Return the corpus root directory, or None if unconfigured."""
    raw = optional_env("EXCALIBUR_CORPUS_DIR")
    if not raw:
        return None
    return Path(raw)


def _validate_corpus_path(root: Path, user_path: str) -> tuple[Path | None, str | None]:
    """Resolve *user_path* under *root*.

    Returns (resolved_path, error).  On success error is None.
    """
    try:
        resolved = (root / user_path).resolve()
    except (ValueError, OSError):
        return None, f"Invalid path: {user_path!r}"
    if not str(resolved).startswith(str(root.resolve())):
        return None, f"Path traversal blocked: {user_path!r}"
    return resolved, None


def _require_root() -> tuple[Path | None, CastResult | None]:
    """Convenience: return (root, None) or (None, error_result)."""
    root = _corpus_root()
    if root is None:
        return None, CastResult(
            success=False,
            error="EXCALIBUR_CORPUS_DIR is not set. Configure it to enable corpus access.",
        )
    if not root.exists():
        return None, CastResult(
            success=False,
            error=f"Corpus directory does not exist: {root}",
        )
    return root, None


# ---------------------------------------------------------------------------
# Cast handlers
# ---------------------------------------------------------------------------


def handle_list_corpus_files(params: dict[str, Any], ctx: RunContext) -> CastResult:
    root, err = _require_root()
    if err:
        return err

    assert root is not None
    sub = params.get("path", ".")
    target, path_err = _validate_corpus_path(root, sub)
    if path_err:
        return CastResult(success=False, error=path_err)

    assert target is not None
    if not target.exists():
        return CastResult(success=False, error=f"Path not found: {sub}")

    if target.is_file():
        return CastResult(success=True, data=[str(target.relative_to(root))])

    entries: list[dict[str, str]] = []
    for child in sorted(target.iterdir()):
        entries.append({
            "name": child.name,
            "type": "dir" if child.is_dir() else "file",
            "relative": str(child.relative_to(root)),
        })
    return CastResult(success=True, data=entries)


def handle_read_corpus_file(params: dict[str, Any], ctx: RunContext) -> CastResult:
    root, err = _require_root()
    if err:
        return err

    assert root is not None
    path_str = params.get("path")
    if not path_str:
        return CastResult(success=False, error="'path' is required.")

    target, path_err = _validate_corpus_path(root, path_str)
    if path_err:
        return CastResult(success=False, error=path_err)

    assert target is not None
    if not target.exists():
        return CastResult(success=False, error=f"File not found: {path_str}")
    if not target.is_file():
        return CastResult(success=False, error=f"Not a file: {path_str}")

    try:
        content = target.read_text()
    except UnicodeDecodeError:
        return CastResult(
            success=False,
            error=f"Cannot read binary file: {path_str}",
        )

    return CastResult(success=True, data={
        "path": str(target.relative_to(root)),
        "content": content,
        "size": target.stat().st_size,
    })


def handle_search_corpus(params: dict[str, Any], ctx: RunContext) -> CastResult:
    root, err = _require_root()
    if err:
        return err

    assert root is not None
    query = params.get("query")
    if not query:
        return CastResult(success=False, error="'query' is required.")

    query_lower = query.lower()
    matches: list[dict[str, Any]] = []
    max_results = 50

    for fpath in sorted(root.rglob("*")):
        if not fpath.is_file():
            continue
        try:
            text = fpath.read_text()
        except (UnicodeDecodeError, PermissionError):
            continue

        lines = text.splitlines()
        for i, line in enumerate(lines, start=1):
            if query_lower in line.lower():
                matches.append({
                    "file": str(fpath.relative_to(root)),
                    "line": i,
                    "text": line.strip()[:200],
                })
                if len(matches) >= max_results:
                    return CastResult(success=True, data={
                        "query": query,
                        "matches": matches,
                        "truncated": True,
                    })
                break  # one match per file is enough for the summary

    return CastResult(success=True, data={
        "query": query,
        "matches": matches,
        "truncated": False,
    })


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register_all(dispatcher) -> None:  # noqa: ANN001
    dispatcher.register("corpus", "list_corpus_files", handle_list_corpus_files)
    dispatcher.register("corpus", "read_corpus_file", handle_read_corpus_file)
    dispatcher.register("corpus", "search_corpus", handle_search_corpus)
