# dycast Sidecar Plan

This folder defines how `dycast` should be absorbed into the project as a collector sidecar.

## Goal

Turn `dycast` from a standalone browser UI into a local collector that:

- accepts a room id
- connects to Douyin live room
- parses realtime messages
- forwards normalized `DycastMessage` payloads to `live_director`

## Live Director targets

Preferred targets:

- `POST http://127.0.0.1:8787/ingest/dycast`
- `WS ws://127.0.0.1:8787/ws/dycast`

Before testing an actual bridge process, start the API:

```bash
python -m uvicorn live_director.api.app:app --host 127.0.0.1 --port 8787
```

## What to keep from dycast

- room connect flow
- websocket signature / room linking logic
- protobuf parsing
- reconnect handling
- extracted message packaging

## What to remove or reduce

- large three-column UI
- manual forwarding UX
- heavy message rendering
- features unrelated to local collector forwarding

## Suggested evolution path

1. Keep the existing dycast codebase.
2. Replace the forwarding destination input with a fixed local bridge config.
3. Keep only a tiny connect/status surface, or hide the UI completely.
4. Forward `DycastMessage` objects to `live_director`.
5. Later, if stable, extract the collector core into a dedicated service.

## Runtime contract

The sidecar should forward objects shaped like:

```json
{
  "payload": {
    "method": "WebcastChatMessage",
    "id": "msg-1",
    "user": {
      "id": "u1",
      "name": "观众A"
    },
    "content": "这个多少钱"
  },
  "auto_execute": true,
  "voice": "Microsoft Huihui Desktop"
}
```

## Status

`live_director` already accepts this contract through:

- `POST /ingest/dycast`
- `WS /ws/dycast`
