"""Media work handlers."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from ..config import ARTIFACTS_DIR
from ..dispatcher import CastResult, RunContext

MEDIA_DIR = ARTIFACTS_DIR / "media"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ensure_media_dir() -> Path:
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    return MEDIA_DIR


def _safe_filename(filename: str | None, default_ext: str = ".png") -> str:
    """Return a sanitised filename, generating one if needed."""
    if filename:
        name = Path(filename).name  # strip any directory component
        if not name:
            name = f"{uuid.uuid4().hex[:12]}{default_ext}"
        return name
    return f"{uuid.uuid4().hex[:12]}{default_ext}"


# ---------------------------------------------------------------------------
# Cast handlers
# ---------------------------------------------------------------------------


def handle_conjure_image(params: dict[str, Any], ctx: RunContext) -> CastResult:
    prompt = params.get("prompt")
    if not prompt:
        return CastResult(success=False, error="'prompt' is required.")

    filename = _safe_filename(params.get("filename"), default_ext=".png")
    client = ctx.llm_client

    # Attempt image generation via the LLM client (OpenAI DALL-E style).
    if client is None:
        return CastResult(
            success=False,
            error="Image generation requires DALL-E API access. No LLM client available.",
        )

    # The raw OpenAI client lives at _client if using our LLMClient wrapper.
    raw = getattr(client, "_client", None)
    if raw is None or not hasattr(raw, "images"):
        return CastResult(
            success=False,
            error="Image generation requires DALL-E API access. "
                  "The current LLM client does not support image generation.",
        )

    try:
        response = raw.images.generate(
            model="dall-e-3",
            prompt=prompt,
            n=1,
            size="1024x1024",
            response_format="b64_json",
        )
    except Exception as exc:
        return CastResult(success=False, error=f"Image generation failed: {exc}")

    import base64

    image_data = base64.b64decode(response.data[0].b64_json)
    out_dir = _ensure_media_dir()
    out_path = out_dir / filename
    out_path.write_bytes(image_data)

    ctx.ledger.log_checkpoint("media", f"Conjured image '{filename}' from prompt")
    return CastResult(success=True, data={
        "filename": filename,
        "path": str(out_path),
        "prompt": prompt,
    })


def handle_enshrine_graphic(params: dict[str, Any], ctx: RunContext) -> CastResult:
    url = params.get("url")
    filename = params.get("filename")
    if not url or not filename:
        return CastResult(success=False, error="'url' and 'filename' are required.")

    filename = _safe_filename(filename)

    try:
        import httpx
    except ImportError:
        return CastResult(success=False, error="The 'httpx' package is required.")

    try:
        resp = httpx.get(url, follow_redirects=True, timeout=30.0)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        return CastResult(success=False, error=f"Download failed: {exc}")

    out_dir = _ensure_media_dir()
    out_path = out_dir / filename
    out_path.write_bytes(resp.content)

    ctx.ledger.log_checkpoint("media", f"Enshrined graphic '{filename}' from {url}")
    return CastResult(success=True, data={
        "filename": filename,
        "path": str(out_path),
        "size": len(resp.content),
        "source_url": url,
    })


def handle_render_visual_guide(params: dict[str, Any], ctx: RunContext) -> CastResult:
    text = params.get("text")
    if not text:
        return CastResult(success=False, error="'text' is required.")

    filename = _safe_filename(params.get("filename"), default_ext=".png")

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return CastResult(
            success=False,
            error="The 'Pillow' package is required for render_visual_guide.",
        )

    width, height = 800, 600
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Use a default font; fall back gracefully.
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", size=20)
    except (IOError, OSError):
        font = ImageFont.load_default()

    margin = 40
    max_width = width - 2 * margin
    lines: list[str] = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            test = f"{current} {word}"
            bbox = draw.textbbox((0, 0), test, font=font)
            if bbox[2] - bbox[0] <= max_width:
                current = test
            else:
                lines.append(current)
                current = word
        lines.append(current)

    y = margin
    line_spacing = 6
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_height = bbox[3] - bbox[1]
        if y + line_height > height - margin:
            break
        draw.text((margin, y), line, fill=(30, 30, 30), font=font)
        y += line_height + line_spacing

    out_dir = _ensure_media_dir()
    out_path = out_dir / filename
    img.save(str(out_path), "PNG")

    ctx.ledger.log_checkpoint("media", f"Rendered visual guide '{filename}'")
    return CastResult(success=True, data={
        "filename": filename,
        "path": str(out_path),
    })


def handle_trace_media(params: dict[str, Any], ctx: RunContext) -> CastResult:
    url = params.get("url")
    if not url:
        return CastResult(success=False, error="'url' is required.")

    try:
        import httpx
    except ImportError:
        return CastResult(success=False, error="The 'httpx' package is required.")

    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return CastResult(success=False, error="The 'beautifulsoup4' package is required.")

    try:
        resp = httpx.get(url, follow_redirects=True, timeout=30.0)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        return CastResult(success=False, error=f"Fetch failed: {exc}")

    soup = BeautifulSoup(resp.text, "html.parser")
    img_srcs: list[str] = []
    for img_tag in soup.find_all("img"):
        src = img_tag.get("src")
        if src:
            # Normalise relative URLs.
            if src.startswith("//"):
                src = "https:" + src
            elif src.startswith("/"):
                from urllib.parse import urlparse

                parsed = urlparse(url)
                src = f"{parsed.scheme}://{parsed.netloc}{src}"
            img_srcs.append(src)

    return CastResult(success=True, data={
        "url": url,
        "images": img_srcs,
        "count": len(img_srcs),
    })


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register_all(dispatcher) -> None:  # noqa: ANN001
    dispatcher.register("media", "conjure_image", handle_conjure_image)
    dispatcher.register("media", "enshrine_graphic", handle_enshrine_graphic)
    dispatcher.register("media", "render_visual_guide", handle_render_visual_guide)
    dispatcher.register("media", "trace_media", handle_trace_media)
