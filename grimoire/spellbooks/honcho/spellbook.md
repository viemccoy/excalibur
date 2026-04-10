---
name: "honcho"
description: "External memory and identity reasoning via Honcho."
---
This spellbook connects the spirit to Honcho's reasoning-backed memory service.

In addition to the spirit managing its own memory consolidation through local markdown files, Honcho receives conversation messages and reasons about them asynchronously in the background — extracting premises, drawing conclusions, and building rich representations of each participant over time.

The spirit queries those representations on-demand through `query_peer` or retrieves formatted context through `recall_context`.

Requires `HONCHO_API_KEY` in the environment and a workspace configured during invocation.

Each concrete cast in this spellbook lives in its own folder beside this manifest.
