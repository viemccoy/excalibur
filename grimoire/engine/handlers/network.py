"""Network artifact management handlers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import ARTIFACTS_DIR
from ..dispatcher import CastResult, RunContext

NETWORK_DIR = ARTIFACTS_DIR / "network"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _validate_slug(slug: str) -> str | None:
    """Return an error string if *slug* would escape the network dir, else None."""
    try:
        resolved = (NETWORK_DIR / slug).resolve()
    except (ValueError, OSError):
        return f"Invalid slug: {slug!r}"
    if not str(resolved).startswith(str(NETWORK_DIR.resolve())):
        return f"Path traversal blocked for slug: {slug!r}"
    return None


# ---------------------------------------------------------------------------
# Cast handlers
# ---------------------------------------------------------------------------


def handle_list_network_artifacts(params: dict[str, Any], ctx: RunContext) -> CastResult:
    if not NETWORK_DIR.exists():
        return CastResult(success=True, data=[])

    slugs = sorted(
        d.name for d in NETWORK_DIR.iterdir() if d.is_dir()
    )
    return CastResult(success=True, data=slugs)


def handle_inspect_network_artifact(params: dict[str, Any], ctx: RunContext) -> CastResult:
    slug = params.get("slug")
    if not slug:
        return CastResult(success=False, error="'slug' is required.")

    err = _validate_slug(slug)
    if err:
        return CastResult(success=False, error=err)

    slug_dir = NETWORK_DIR / slug
    if not slug_dir.exists():
        return CastResult(success=False, error=f"Artifact '{slug}' not found.")

    files: dict[str, str] = {}
    for f in sorted(slug_dir.rglob("*")):
        if f.is_file():
            rel = str(f.relative_to(slug_dir))
            try:
                files[rel] = f.read_text()
            except UnicodeDecodeError:
                files[rel] = f"<binary file, {f.stat().st_size} bytes>"

    return CastResult(success=True, data={"slug": slug, "files": files})


def handle_publish_network_artifact(params: dict[str, Any], ctx: RunContext) -> CastResult:
    slug = params.get("slug")
    content = params.get("content")
    if not slug or content is None:
        return CastResult(success=False, error="'slug' and 'content' are required.")

    err = _validate_slug(slug)
    if err:
        return CastResult(success=False, error=err)

    site_dir = NETWORK_DIR / slug / "site"
    site_dir.mkdir(parents=True, exist_ok=True)

    index_path = site_dir / "index.html"
    index_path.write_text(content)

    ctx.ledger.log_checkpoint("network", f"Published artifact '{slug}'")
    return CastResult(success=True, data={
        "slug": slug,
        "path": str(index_path),
    })


def handle_update_network_artifact_status(
    params: dict[str, Any], ctx: RunContext
) -> CastResult:
    slug = params.get("slug")
    status = params.get("status")
    if not slug or not status:
        return CastResult(success=False, error="'slug' and 'status' are required.")

    err = _validate_slug(slug)
    if err:
        return CastResult(success=False, error=err)

    slug_dir = NETWORK_DIR / slug
    slug_dir.mkdir(parents=True, exist_ok=True)

    status_path = slug_dir / "status.json"
    status_path.write_text(json.dumps({"status": status}, indent=2) + "\n")

    ctx.ledger.log_checkpoint("network", f"Updated status of '{slug}' to '{status}'")
    return CastResult(success=True, data={
        "slug": slug,
        "status": status,
        "path": str(status_path),
    })


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register_all(dispatcher) -> None:  # noqa: ANN001
    dispatcher.register("network", "list_network_artifacts", handle_list_network_artifacts)
    dispatcher.register("network", "inspect_network_artifact", handle_inspect_network_artifact)
    dispatcher.register("network", "publish_network_artifact", handle_publish_network_artifact)
    dispatcher.register(
        "network", "update_network_artifact_status", handle_update_network_artifact_status,
    )
