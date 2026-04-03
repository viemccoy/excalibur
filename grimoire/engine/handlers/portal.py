"""Portal management handlers."""

from __future__ import annotations

from datetime import date
from typing import Any

from ..config import PORTALS_DIR, STATE_DIR
from ..dispatcher import CastResult, RunContext


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_PHASE_NAMES = {
    0: "New Moon",
    1: "First Quarter",
    2: "Full Moon",
    3: "Last Quarter",
}


def _portal_state_dir(name: str) -> Any:
    """Return vessel/state/portals/{name}/ path."""
    from pathlib import Path  # local to keep top-level imports slim

    return STATE_DIR / "portals" / name


# ---------------------------------------------------------------------------
# Cast handlers
# ---------------------------------------------------------------------------


def handle_list_portals(params: dict[str, Any], ctx: RunContext) -> CastResult:
    if not PORTALS_DIR.exists():
        return CastResult(success=True, data=[])

    portals = sorted(p.stem for p in PORTALS_DIR.glob("*.md"))
    return CastResult(success=True, data=portals)


def handle_inspect_portal(params: dict[str, Any], ctx: RunContext) -> CastResult:
    name = params.get("name")
    if not name:
        return CastResult(success=False, error="'name' is required.")

    # Read the manifest from grimoire/portals/{name}.md
    manifest_path = PORTALS_DIR / f"{name}.md"
    manifest_text = ""
    if manifest_path.exists():
        manifest_text = manifest_path.read_text()

    # Read runtime state files from vessel/state/portals/{name}/
    state_dir = _portal_state_dir(name)
    state_files: dict[str, str] = {}
    if state_dir.exists():
        for f in sorted(state_dir.iterdir()):
            if f.is_file():
                state_files[f.name] = f.read_text()

    return CastResult(success=True, data={
        "name": name,
        "manifest": manifest_text,
        "state": state_files,
    })


def handle_update_portal_section(params: dict[str, Any], ctx: RunContext) -> CastResult:
    portal = params.get("portal")
    section = params.get("section")
    content = params.get("content")

    if not portal or not section or content is None:
        return CastResult(success=False, error="'portal', 'section', and 'content' are required.")

    state_dir = _portal_state_dir(portal)
    state_dir.mkdir(parents=True, exist_ok=True)

    target = state_dir / f"{section}.md"
    target.write_text(content)

    ctx.ledger.log_checkpoint("portal", f"Updated {portal}/{section}")
    return CastResult(success=True, data={
        "portal": portal,
        "section": section,
        "path": str(target),
    })


def handle_moon_phase(params: dict[str, Any], ctx: RunContext) -> CastResult:
    try:
        from astral import moon
    except ImportError:
        return CastResult(success=False, error="The 'astral' package is required for moon_phase.")

    phase_value = moon.phase(date.today())

    if phase_value < 7:
        phase_name = "New Moon"
    elif phase_value < 14:
        phase_name = "First Quarter"
    elif phase_value < 21:
        phase_name = "Full Moon"
    else:
        phase_name = "Last Quarter"

    illumination = round(abs(phase_value - 14) / 14 * 100, 1)
    # Invert so full moon = 100%, new moon ~ 0%
    illumination = round(100.0 - illumination, 1)

    return CastResult(success=True, data={
        "phase": phase_name,
        "phase_value": round(phase_value, 2),
        "illumination_pct": illumination,
    })


def handle_read_celestial_state(params: dict[str, Any], ctx: RunContext) -> CastResult:
    try:
        from astral import LocationInfo, moon
        from astral.sun import sun
    except ImportError:
        return CastResult(
            success=False,
            error="The 'astral' package is required for read_celestial_state.",
        )

    loc = LocationInfo("San Francisco", "USA", "America/Los_Angeles", 37.7749, -122.4194)
    today = date.today()

    try:
        s = sun(loc.observer, date=today, tzinfo=loc.timezone)
    except Exception as exc:
        return CastResult(success=False, error=f"Sun calculation failed: {exc}")

    phase_value = moon.phase(today)
    if phase_value < 7:
        moon_phase = "New Moon"
    elif phase_value < 14:
        moon_phase = "First Quarter"
    elif phase_value < 21:
        moon_phase = "Full Moon"
    else:
        moon_phase = "Last Quarter"

    return CastResult(success=True, data={
        "sunrise": s["sunrise"].isoformat(),
        "sunset": s["sunset"].isoformat(),
        "noon": s["noon"].isoformat(),
        "moon_phase": moon_phase,
        "moon_phase_value": round(phase_value, 2),
        "location": loc.name,
        "timezone": loc.timezone,
    })


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register_all(dispatcher) -> None:  # noqa: ANN001
    dispatcher.register("portal", "list_portals", handle_list_portals)
    dispatcher.register("portal", "inspect_portal", handle_inspect_portal)
    dispatcher.register("portal", "update_portal_section", handle_update_portal_section)
    dispatcher.register("portal", "moon_phase", handle_moon_phase)
    dispatcher.register("portal", "read_celestial_state", handle_read_celestial_state)
