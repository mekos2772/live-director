# dycast Patch Notes

This file records the intended minimal modifications to the upstream `dycast` project.

## Patch target

Upstream project: `skmcj/dycast`

Local fork path:

```text
vendor/dycast
```

## Minimal patch goals

### 1. Fix the forwarding destination

Instead of asking the user for a forwarding URL in the UI, default to local configuration:

- `http://127.0.0.1:8787/ingest/dycast`
or
- `ws://127.0.0.1:8787/ws/dycast`

Status:

- implemented through `src/core/local.ts`
- relay now accepts `http/https` in addition to `ws/wss`

### 2. Reduce the UI surface

Prefer one of these:

- keep a tiny connect/status page
- or keep the app hidden/minimal and only show connection state

The collector does not need to render the full message list anymore.

Status:

- collector mode narrows the center message region and prefers local relay defaults

### 3. Preserve forwarding payload shape

Forward the already packaged `DyMessage` / `DycastMessage`-style JSON so that `live_director`
does not need to understand dycast internals.

Status:

- implemented by wrapping each forwarded message in a live_director ingest envelope

### 4. Add a fixed local profile

Suggested local profile:

```json
{
  "transport": "http",
  "http_url": "http://127.0.0.1:8787/ingest/dycast",
  "auto_execute": true,
  "voice": "Microsoft Huihui Desktop"
}
```

### 5. Leave room connect and parsing logic alone

Do not rewrite:

- signature calculation
- room connect flow
- protobuf parsing
- reconnect handling

Those are the risky parts already solved by dycast.

## Build verification

Local fork build verification completed successfully with:

```bash
npm run build
```
