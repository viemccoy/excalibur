"""Markdown manifest parser using YAML front-matter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import frontmatter


def load_manifest(path: str | Path) -> dict[str, Any]:
    """Parse a markdown file and return front-matter keys plus ``body``."""
    path = Path(path)
    post = frontmatter.load(str(path))
    data: dict[str, Any] = dict(post.metadata)
    data["body"] = post.content
    data["_path"] = str(path)
    return data
