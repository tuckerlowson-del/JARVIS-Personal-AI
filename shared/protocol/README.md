# JARVIS wire protocol v1

Messages are UTF-8 JSON objects sent over a TLS WebSocket. Frames are limited to 1 MiB. Each request and authentication frame carries a unique or fixed `id` and a `sent_at` Unix timestamp; timestamps more than five minutes from the agent clock are rejected. Replies echo the request ID. Events carry a `topic` and a `payload`.

```json
{"protocol_version":1,"type":"request","id":"req-1","sent_at":1798228800.0,"method":"system.status","params":{}}
{"protocol_version":1,"type":"response","id":"req-1","sent_at":1798228800.1,"ok":true,"result":{"cpu_percent":4.2}}
```

The first application frame is `auth` with the paired device ID and bearer token. The desktop checks that both identify the same paired record. All following request frames use the schema in `envelope.schema.json`. Authentication and authorization are separate: a paired phone can still be denied an unapproved capability.

Binary stream frames start with `JVS1`, then an unsigned 64-bit Unix-millisecond timestamp and a JPEG payload. Stream statistics are separate `stream.stats` events. A receiver measures displayed frames; the host never reports requested FPS as achieved FPS.

## RPC methods

| Method | Purpose | Permission |
| --- | --- | --- |
| `system.status`, `capabilities.get` | Read host health and support | Pre-approved read-only |
| `apps.list`, `games.list` | Discover launchable apps and games | Pre-approved read-only |
| `apps.launch`, `games.launch` | Launch a discovered desktop entry | User-enabled capability |
| `browser.open`, `browser.fetch` | Open a public URL or fetch bounded public text | User-enabled capability |
| `files.list`, `files.search`, `files.read` | Use configured file roots | User-enabled capability |
| `files.create`, `files.copy`, `files.move` | Scoped file operations | User-enabled; exact approval for consequential moves |
| `files.delete` | Delete a scoped file | Exact, expiring approval required |
| `control.start`, `control.stop`, `input.send` | Remote input during an explicit session | User-enabled; session required |
| `stream.start`, `stream.stop` | Low-resource live view | User-enabled; actual telemetry returned |
| `tasks.create`, `tasks.list`, `tasks.cancel` | Plan, run, and inspect a bounded task | User-enabled tools checked per step |
| `approvals.list`, `approvals.respond` | Review one exact pending action | Paired device; approval binds exact arguments |
| `memory.list`, `memory.set`, `memory.delete`, `memory.export` | User-controlled memory | Paired device |
| `settings.capabilities` | Enable or disable capability grants | Authenticated user action |
| `wol.send` | Send a configured Wake-on-LAN packet | Explicit local configuration required |
