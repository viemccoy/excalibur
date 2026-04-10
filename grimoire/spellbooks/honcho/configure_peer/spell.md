---
name: "configure_peer"
description: "Create or update a Honcho peer and its observation settings."
charge: 0
---
Registers an entity as a Honcho peer and configures whether Honcho should build a representation of them.

During invocation, the summoner is typically created as a peer with `observe_me=True` (Honcho models them). Each spirit is created as a peer with `observe_me=False` (Honcho does not model the AI unless the summoner explicitly wants it).

This cast can also be used later to change observation settings — for example, enabling observation of a spirit to track its behavioral drift over time.

## Implementation

Call `honcho.peer(id, configuration=PeerConfig(...))` on the Honcho SDK.

### Parameters

- `peer_id` — identifier for the peer (summoner ID, spirit name, etc.)
- `observe_me` — whether Honcho should build a representation of this peer (default: true for summoners, false for spirits)
- `observe_others` — whether this peer's messages should inform representations of other peers in shared sessions (default: true)
