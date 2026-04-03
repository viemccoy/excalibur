"""System prompt assembly for spirit runs."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from .chargebook import ChargeTracker
from .config import TIMEZONE
from .spirit import Spirit
from .spellbook import CastInfo


def build_system_prompt(
    spirit: Spirit,
    open_spellbooks: set[str],
    available_casts: list[CastInfo],
    charge: ChargeTracker,
    long_term_memory: str = "",
    window_memory: str = "",
    daily_tail: str = "",
) -> str:
    """Assemble the full system prompt the spirit sees each turn."""
    now = datetime.now(ZoneInfo(TIMEZONE))
    parts: list[str] = []

    # Cornerstone (the <excalibur>/<cornerstone> block)
    parts.append(spirit.cornerstone_text.strip())

    # Temporal context
    parts.append(f"\n<context>\nCurrent time: {now.strftime('%Y-%m-%d %H:%M %Z')}\n</context>")

    # Charge state
    cs = charge.state()
    parts.append(
        f"\n<charge>\nRemaining: {cs['current']} / {cs['cap']}  |  Spent this run: {cs['total_spent']}\n</charge>"
    )

    # Open spellbooks and available casts
    lines = ["<spellbooks>", f"Open: {', '.join(sorted(open_spellbooks))}"]
    for cast in sorted(available_casts, key=lambda c: (c.spellbook, c.name)):
        cost = charge.cost_of(cast.spellbook, cast.name)
        cost_tag = f" [charge {cost}]" if cost > 0 else ""
        lines.append(f"  {cast.spellbook}/{cast.name}{cost_tag} — {cast.description}")
    lines.append("</spellbooks>")
    parts.append("\n".join(lines))

    # Memory context
    if long_term_memory.strip():
        parts.append(f"\n<long_term_memory>\n{long_term_memory.strip()}\n</long_term_memory>")
    if window_memory.strip():
        parts.append(f"\n<recent_memory>\n{window_memory.strip()}\n</recent_memory>")

    # Daily thread tail for continuity
    if daily_tail.strip():
        parts.append(f"\n<daily_thread_tail>\n{daily_tail.strip()}\n</daily_thread_tail>")

    return "\n\n".join(parts)


def build_tool_definitions(casts: list[CastInfo]) -> list[dict[str, Any]]:
    """Convert available casts into OpenAI function-calling tool definitions."""
    tools: list[dict[str, Any]] = []
    for cast in casts:
        tool_name = f"{cast.spellbook}__{cast.name}"
        # Build a generic parameters schema. Specific casts get refined
        # parameters from their handler registration.
        tools.append({
            "type": "function",
            "function": {
                "name": tool_name,
                "description": f"[{cast.spellbook}] {cast.description}",
                "parameters": _CAST_PARAMS.get(
                    (cast.spellbook, cast.name),
                    {"type": "object", "properties": {}, "required": []},
                ),
            },
        })
    return tools


# Explicit parameter schemas per cast. Casts not listed here accept no params.
_CAST_PARAMS: dict[tuple[str, str], dict[str, Any]] = {
    # --- adept ---
    ("adept", "open_spellbook"): {
        "type": "object",
        "properties": {"spellbook": {"type": "string", "description": "Name of the spellbook to open."}},
        "required": ["spellbook"],
    },
    ("adept", "halt_activity"): {
        "type": "object",
        "properties": {"target": {"type": "string", "description": "'all' or a working/ritual name."}},
        "required": ["target"],
    },
    ("adept", "reclaim_charge"): {
        "type": "object",
        "properties": {
            "amount": {"type": "integer", "description": "Charge amount to reclaim."},
            "justification": {"type": "string", "description": "What durable progress justifies this reclaim."},
        },
        "required": ["amount", "justification"],
    },
    ("adept", "relay_to_summoner"): {
        "type": "object",
        "properties": {"message": {"type": "string"}},
        "required": ["message"],
    },
    ("adept", "send_signal"): {
        "type": "object",
        "properties": {
            "recipient": {"type": "string", "description": "Signal recipient identifier."},
            "message": {"type": "string"},
        },
        "required": ["message"],
    },
    ("adept", "send_user_update"): {
        "type": "object",
        "properties": {"message": {"type": "string", "description": "Brief status update for the summoner."}},
        "required": ["message"],
    },
    ("adept", "codex_emanation"): {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "Coding task for the emanation."},
            "charge": {"type": "integer", "description": "Charge to allocate (default: emanation_charge)."},
        },
        "required": ["task"],
    },
    ("adept", "echo_emanation"): {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "Task for parallel same-model subruns."},
            "count": {"type": "integer", "description": "Number of parallel passes (default 2)."},
            "charge_per": {"type": "integer", "description": "Charge per pass."},
        },
        "required": ["task"],
    },
    ("adept", "genius_emanation"): {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "Task for a stronger-model pass."},
            "charge": {"type": "integer", "description": "Charge to allocate."},
        },
        "required": ["task"],
    },
    ("adept", "kimi_emanation"): {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "Task for an alternate-provider pass."},
            "charge": {"type": "integer", "description": "Charge to allocate."},
        },
        "required": ["task"],
    },
    # --- artifact ---
    ("artifact", "list_artifacts"): {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Subpath under artifacts/ to list. Defaults to root."}},
    },
    ("artifact", "read_artifact"): {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Path relative to artifacts/."}},
        "required": ["path"],
    },
    ("artifact", "create_artifact"): {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Path relative to artifacts/."},
            "content": {"type": "string", "description": "File content."},
        },
        "required": ["path", "content"],
    },
    ("artifact", "edit_artifact"): {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Path relative to artifacts/."},
            "content": {"type": "string", "description": "New file content."},
        },
        "required": ["path", "content"],
    },
    ("artifact", "create_artifact_folder"): {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Folder path relative to artifacts/."}},
        "required": ["path"],
    },
    ("artifact", "move_artifact"): {
        "type": "object",
        "properties": {
            "source": {"type": "string", "description": "Current path relative to artifacts/."},
            "destination": {"type": "string", "description": "New path relative to artifacts/."},
        },
        "required": ["source", "destination"],
    },
    ("artifact", "archive_artifact"): {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Path relative to artifacts/ to archive."}},
        "required": ["path"],
    },
    ("artifact", "search_artifacts"): {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "Search string."}},
        "required": ["query"],
    },
    # --- memory ---
    ("memory", "list_memory_files"): {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Subpath under spirit memories/ to list."}},
    },
    ("memory", "read_memory_file"): {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Path relative to memories/."}},
        "required": ["path"],
    },
    ("memory", "write_memory_file"): {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Path relative to memories/."},
            "content": {"type": "string", "description": "File content."},
        },
        "required": ["path", "content"],
    },
    ("memory", "move_memory_file"): {
        "type": "object",
        "properties": {
            "source": {"type": "string"},
            "destination": {"type": "string"},
        },
        "required": ["source", "destination"],
    },
    ("memory", "delete_memory_file"): {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
    ("memory", "search_memories"): {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    },
    # --- working ---
    ("working", "begin_working"): {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Short name for this working."},
            "description": {"type": "string", "description": "What the working should accomplish."},
            "task_prompt": {"type": "string", "description": "Detailed task prompt."},
            "charge": {"type": "integer", "description": "Charge to allocate."},
        },
        "required": ["name", "task_prompt"],
    },
    ("working", "cease_working"): {
        "type": "object",
        "properties": {"name": {"type": "string", "description": "Working name or ID."}},
        "required": ["name"],
    },
    ("working", "inspect_working"): {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    },
    ("working", "list_workings"): {"type": "object", "properties": {}},
    ("working", "record_checkpoint"): {
        "type": "object",
        "properties": {"message": {"type": "string", "description": "Checkpoint note."}},
        "required": ["message"],
    },
    # --- questbook ---
    ("questbook", "list_questbook"): {
        "type": "object",
        "properties": {"path": {"type": "string"}},
    },
    ("questbook", "read_quest"): {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
    ("questbook", "write_quest"): {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
        },
        "required": ["path", "content"],
    },
    ("questbook", "edit_quest"): {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
        },
        "required": ["path", "content"],
    },
    ("questbook", "archive_quest"): {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
    ("questbook", "move_quest"): {
        "type": "object",
        "properties": {
            "source": {"type": "string"},
            "destination": {"type": "string"},
        },
        "required": ["source", "destination"],
    },
    ("questbook", "create_quest_folder"): {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
    ("questbook", "search_questbook"): {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    },
    # --- ritual ---
    ("ritual", "list_rituals"): {"type": "object", "properties": {}},
    ("ritual", "read_ritual"): {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    },
    # --- portal ---
    ("portal", "list_portals"): {"type": "object", "properties": {}},
    ("portal", "inspect_portal"): {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    },
    ("portal", "update_portal_section"): {
        "type": "object",
        "properties": {
            "portal": {"type": "string"},
            "section": {"type": "string"},
            "content": {"type": "string"},
        },
        "required": ["portal", "section", "content"],
    },
    ("portal", "moon_phase"): {"type": "object", "properties": {}},
    ("portal", "read_celestial_state"): {"type": "object", "properties": {}},
    # --- network ---
    ("network", "list_network_artifacts"): {"type": "object", "properties": {}},
    ("network", "inspect_network_artifact"): {
        "type": "object",
        "properties": {"slug": {"type": "string"}},
        "required": ["slug"],
    },
    ("network", "publish_network_artifact"): {
        "type": "object",
        "properties": {
            "slug": {"type": "string"},
            "content": {"type": "string", "description": "HTML or markdown content for the site."},
        },
        "required": ["slug", "content"],
    },
    ("network", "update_network_artifact_status"): {
        "type": "object",
        "properties": {
            "slug": {"type": "string"},
            "status": {"type": "string"},
        },
        "required": ["slug", "status"],
    },
    # --- corpus ---
    ("corpus", "list_corpus_files"): {
        "type": "object",
        "properties": {"path": {"type": "string"}},
    },
    ("corpus", "read_corpus_file"): {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
    ("corpus", "search_corpus"): {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    },
    # --- media ---
    ("media", "conjure_image"): {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "Image generation prompt."},
            "filename": {"type": "string"},
        },
        "required": ["prompt"],
    },
    ("media", "enshrine_graphic"): {
        "type": "object",
        "properties": {
            "url": {"type": "string"},
            "filename": {"type": "string"},
        },
        "required": ["url", "filename"],
    },
    ("media", "render_visual_guide"): {
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "filename": {"type": "string"},
        },
        "required": ["text"],
    },
    ("media", "trace_media"): {
        "type": "object",
        "properties": {"url": {"type": "string"}},
        "required": ["url"],
    },
    # --- web ---
    ("web", "web_search"): {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    },
    ("web", "scry_url"): {
        "type": "object",
        "properties": {"url": {"type": "string"}},
        "required": ["url"],
    },
    ("web", "behold_page"): {
        "type": "object",
        "properties": {"url": {"type": "string"}},
        "required": ["url"],
    },
    ("web", "trace_links"): {
        "type": "object",
        "properties": {"url": {"type": "string"}},
        "required": ["url"],
    },
    ("web", "walk_branch"): {
        "type": "object",
        "properties": {
            "url": {"type": "string"},
            "depth": {"type": "integer", "description": "Max link depth (default 2)."},
            "max_pages": {"type": "integer", "description": "Max pages to visit (default 10)."},
        },
        "required": ["url"],
    },
    ("web", "download_pdf"): {
        "type": "object",
        "properties": {
            "url": {"type": "string"},
            "filename": {"type": "string"},
        },
        "required": ["url"],
    },
    ("web", "enshrine_snapshot"): {
        "type": "object",
        "properties": {
            "url": {"type": "string"},
            "filename": {"type": "string"},
        },
        "required": ["url"],
    },
    ("web", "website_to_pdf"): {
        "type": "object",
        "properties": {
            "url": {"type": "string"},
            "filename": {"type": "string"},
        },
        "required": ["url"],
    },
}
