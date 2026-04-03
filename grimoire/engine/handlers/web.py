"""Web operations handlers."""

from __future__ import annotations

import re
import uuid
from collections import deque
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

from ..config import ARTIFACTS_DIR, optional_env
from ..dispatcher import CastResult, RunContext

LIBRARY_DIR = ARTIFACTS_DIR / "library"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ensure_library_dir() -> Path:
    LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    return LIBRARY_DIR


def _get_httpx():  # noqa: ANN202
    try:
        import httpx
        return httpx, None
    except ImportError:
        return None, CastResult(success=False, error="The 'httpx' package is required.")


def _get_bs4():  # noqa: ANN202
    try:
        from bs4 import BeautifulSoup
        return BeautifulSoup, None
    except ImportError:
        return None, CastResult(success=False, error="The 'beautifulsoup4' package is required.")


def _fetch(url: str, *, timeout: float = 30.0) -> tuple[Any | None, CastResult | None]:
    """Fetch a URL, returning (response, None) or (None, error_result)."""
    httpx, err = _get_httpx()
    if err:
        return None, err
    try:
        resp = httpx.get(url, follow_redirects=True, timeout=timeout)
        resp.raise_for_status()
        return resp, None
    except httpx.HTTPError as exc:
        return None, CastResult(success=False, error=f"Fetch failed: {exc}")


def _clean_text(html: str) -> tuple[str, str]:
    """Extract title and clean body text from HTML."""
    BeautifulSoup, err = _get_bs4()
    if err:
        return "", html

    soup = BeautifulSoup(html, "html.parser")

    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()

    # Remove script and style elements.
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    text = soup.get_text(separator="\n")
    # Collapse runs of blank lines.
    lines = [line.strip() for line in text.splitlines()]
    text = "\n".join(line for line in lines if line)

    return title, text


def _html_to_markdown(html: str) -> str:
    """Convert HTML to a simple clean-text markdown representation."""
    BeautifulSoup, err = _get_bs4()
    if err:
        return html

    soup = BeautifulSoup(html, "html.parser")

    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    parts: list[str] = []

    title_tag = soup.find("title")
    if title_tag and title_tag.string:
        parts.append(f"# {title_tag.string.strip()}\n")

    for heading in soup.find_all(re.compile(r"^h[1-6]$")):
        level = int(heading.name[1])
        text = heading.get_text(strip=True)
        if text:
            parts.append(f"{'#' * level} {text}\n")

    body_text = soup.get_text(separator="\n")
    lines = [line.strip() for line in body_text.splitlines()]
    body = "\n".join(line for line in lines if line)
    parts.append(body)

    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Cast handlers
# ---------------------------------------------------------------------------


def handle_web_search(params: dict[str, Any], ctx: RunContext) -> CastResult:
    query = params.get("query")
    if not query:
        return CastResult(success=False, error="'query' is required.")

    api_key = optional_env("EXCALIBUR_SEARCH_API_KEY")
    if not api_key:
        return CastResult(
            success=False,
            error="EXCALIBUR_SEARCH_API_KEY is not set. "
                  "Configure a search API key to enable web_search.",
        )

    httpx, err = _get_httpx()
    if err:
        return err
    BeautifulSoup, bs_err = _get_bs4()
    if bs_err:
        return bs_err

    # Fallback: DuckDuckGo HTML scrape.
    try:
        resp = httpx.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            headers={"User-Agent": "Excalibur/1.0"},
            follow_redirects=True,
            timeout=15.0,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        return CastResult(success=False, error=f"Search request failed: {exc}")

    soup = BeautifulSoup(resp.text, "html.parser")
    results: list[dict[str, str]] = []
    for r in soup.select(".result"):
        title_el = r.select_one(".result__title a")
        snippet_el = r.select_one(".result__snippet")
        if title_el:
            href = title_el.get("href", "")
            results.append({
                "title": title_el.get_text(strip=True),
                "url": href,
                "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
            })
        if len(results) >= 10:
            break

    return CastResult(success=True, data={"query": query, "results": results})


def handle_scry_url(params: dict[str, Any], ctx: RunContext) -> CastResult:
    url = params.get("url")
    if not url:
        return CastResult(success=False, error="'url' is required.")

    resp, err = _fetch(url)
    if err:
        return err

    title, text = _clean_text(resp.text)
    word_count = len(text.split())

    return CastResult(success=True, data={
        "url": url,
        "title": title,
        "text": text[:10000],
        "word_count": word_count,
        "truncated": len(text) > 10000,
    })


def handle_behold_page(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Alias for scry_url. Browser-backed rendering is deferred."""
    return handle_scry_url(params, ctx)


def handle_trace_links(params: dict[str, Any], ctx: RunContext) -> CastResult:
    url = params.get("url")
    if not url:
        return CastResult(success=False, error="'url' is required.")

    resp, err = _fetch(url)
    if err:
        return err

    BeautifulSoup, bs_err = _get_bs4()
    if bs_err:
        return bs_err

    soup = BeautifulSoup(resp.text, "html.parser")
    links: list[str] = []
    seen: set[str] = set()
    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"]
        absolute = urljoin(url, href)
        # Strip fragments.
        absolute = absolute.split("#")[0]
        if absolute and absolute not in seen:
            seen.add(absolute)
            links.append(absolute)

    return CastResult(success=True, data={
        "url": url,
        "links": links,
        "count": len(links),
    })


def handle_walk_branch(params: dict[str, Any], ctx: RunContext) -> CastResult:
    start_url = params.get("url")
    if not start_url:
        return CastResult(success=False, error="'url' is required.")

    max_depth = int(params.get("depth", 2))
    max_pages = int(params.get("max_pages", 10))

    httpx_mod, err = _get_httpx()
    if err:
        return err
    BeautifulSoup, bs_err = _get_bs4()
    if bs_err:
        return bs_err

    parsed_start = urlparse(start_url)
    base_domain = parsed_start.netloc

    visited: dict[str, int] = {}  # url -> depth
    queue: deque[tuple[str, int]] = deque([(start_url, 0)])
    sitemap: list[dict[str, Any]] = []

    while queue and len(visited) < max_pages:
        current_url, depth = queue.popleft()
        if current_url in visited:
            continue

        try:
            resp = httpx_mod.get(current_url, follow_redirects=True, timeout=15.0)
            resp.raise_for_status()
        except Exception:
            continue

        visited[current_url] = depth
        title, _ = _clean_text(resp.text)
        sitemap.append({
            "url": current_url,
            "title": title,
            "depth": depth,
        })

        if depth >= max_depth:
            continue

        soup = BeautifulSoup(resp.text, "html.parser")
        for a_tag in soup.find_all("a", href=True):
            href = urljoin(current_url, a_tag["href"]).split("#")[0]
            parsed = urlparse(href)
            if parsed.netloc == base_domain and href not in visited:
                queue.append((href, depth + 1))

    return CastResult(success=True, data={
        "start_url": start_url,
        "pages_visited": len(sitemap),
        "max_depth": max_depth,
        "sitemap": sitemap,
    })


def handle_download_pdf(params: dict[str, Any], ctx: RunContext) -> CastResult:
    url = params.get("url")
    if not url:
        return CastResult(success=False, error="'url' is required.")

    filename = params.get("filename")
    if not filename:
        filename = f"{uuid.uuid4().hex[:12]}.pdf"
    filename = Path(filename).name  # strip directory components

    resp, err = _fetch(url)
    if err:
        return err

    content_type = resp.headers.get("content-type", "")
    if "pdf" not in content_type.lower() and not url.lower().endswith(".pdf"):
        return CastResult(
            success=False,
            error=f"URL does not appear to serve a PDF (content-type: {content_type}).",
        )

    out_dir = _ensure_library_dir()
    out_path = out_dir / filename
    out_path.write_bytes(resp.content)

    ctx.ledger.log_checkpoint("web", f"Downloaded PDF '{filename}' from {url}")
    return CastResult(success=True, data={
        "filename": filename,
        "path": str(out_path),
        "size": len(resp.content),
        "source_url": url,
    })


def handle_enshrine_snapshot(params: dict[str, Any], ctx: RunContext) -> CastResult:
    url = params.get("url")
    if not url:
        return CastResult(success=False, error="'url' is required.")

    filename = params.get("filename")
    if not filename:
        filename = f"{uuid.uuid4().hex[:12]}.md"
    filename = Path(filename).name
    if not filename.endswith(".md"):
        filename += ".md"

    resp, err = _fetch(url)
    if err:
        return err

    markdown = _html_to_markdown(resp.text)

    out_dir = _ensure_library_dir()
    out_path = out_dir / filename
    out_path.write_text(markdown)

    ctx.ledger.log_checkpoint("web", f"Enshrined snapshot '{filename}' from {url}")
    return CastResult(success=True, data={
        "filename": filename,
        "path": str(out_path),
        "source_url": url,
        "word_count": len(markdown.split()),
    })


def handle_website_to_pdf(params: dict[str, Any], ctx: RunContext) -> CastResult:
    """Download PDF from URL.

    Full page-rendering to PDF requires Playwright, which is not yet wired
    up.  For now this behaves identically to download_pdf.
    """
    result = handle_download_pdf(params, ctx)
    if result.success and result.data:
        result.data["note"] = (
            "Full page rendering to PDF requires Playwright. "
            "This result is a direct download of the URL content."
        )
    return result


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register_all(dispatcher) -> None:  # noqa: ANN001
    dispatcher.register("web", "web_search", handle_web_search)
    dispatcher.register("web", "scry_url", handle_scry_url)
    dispatcher.register("web", "behold_page", handle_behold_page)
    dispatcher.register("web", "trace_links", handle_trace_links)
    dispatcher.register("web", "walk_branch", handle_walk_branch)
    dispatcher.register("web", "download_pdf", handle_download_pdf)
    dispatcher.register("web", "enshrine_snapshot", handle_enshrine_snapshot)
    dispatcher.register("web", "website_to_pdf", handle_website_to_pdf)
