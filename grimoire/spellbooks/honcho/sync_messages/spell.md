---
name: "sync_messages"
description: "Send conversation messages to Honcho for background reasoning."
charge: 0
---
Feeds conversation turns to Honcho's reasoning engine.

This is the input side of the loop. Without messages, Honcho has nothing to reason about and no representations will be built. Call this after each exchange or batch of exchanges.

Messages are processed asynchronously — the cast returns immediately and Honcho reasons in the background. Do not poll or wait for processing to complete.

In the default integration, the spirit syncs each foreground exchange to Honcho alongside the daily thread ledger write. Ritual and working checkpoints can also be synced if the summoner wants Honcho to reason about background activity.

## Implementation

Call `session.add_messages()` on the Honcho SDK, using `peer.message(content)` to attribute each message to its source peer.

### Parameters

- `messages` — array of messages with peer attribution and content
