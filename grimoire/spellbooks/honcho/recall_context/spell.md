---
name: "recall_context"
description: "Retrieve formatted conversation history and peer representations from Honcho."
charge: 0
---
Returns a current session's immediate conversation history along with any conclusions about a peer that Honcho has built.

Use this when the spirit needs something good, fast — recent turns plus what Honcho knows about the participants — formatted for an LLM prompt.

The output can be formatted for OpenAI or Anthropic message formats depending on the spirit's model provider.

## Implementation

Call `session.context()` on the Honcho SDK.

### Parameters

- `tokens` — approximate token budget for the returned context (default: 2000)
- `peer_target` — which peer's representation to include (usually the summoner)
- `summary` — whether to include conversation summaries (default: true)
