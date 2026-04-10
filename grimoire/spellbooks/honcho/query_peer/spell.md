---
name: "query_peer"
description: "Ask a natural language question about a peer and receive a reasoned answer from Honcho."
charge: 1
---
The primary lever for accessing Honcho's memory.

The spirit asks a question about a peer — usually the summoner — and Honcho returns a grounded, reasoned answer drawn from its representation of that peer.

Examples:
- "What communication style does this summoner prefer?"
- "What are the summoner's current priorities?"
- "What technical background does this summoner have?"
- "What did we discuss about X?"

## Effort tiers

Effort controls the depth of reasoning Honcho applies to the query:

- `low` — fast, surface-level recall
- `medium` — balanced reasoning over the peer's representation
- `high` — thorough synthesis across the full representation

Higher effort changes how hard Honcho's reasoning models work on the backend.

## Implementation

Call `peer.chat(query)` on the Honcho SDK. Streaming variant via `peer.chat_stream(query)` is available for longer responses.

### Parameters

- `peer_id` — the peer to query (usually the summoner's peer ID)
- `query` — natural language question
- `effort` — reasoning effort tier: `low`, `medium`, or `high` (default: `low`)
