# Android and desktop protocol

The shared v1 schema is in `shared/protocol/envelope.schema.json`. Direct sessions use TLS WebSockets at `/v1/socket`; the first JSON frame authenticates the paired phone by matching its device ID and token. Every JSON envelope carries a Unix timestamp, and messages older than five minutes are rejected. RPC requests are correlated by `id`; the desktop returns a success result or stable error code. Events carry task, approval, and stream telemetry topics.

Pairing uses an HTTPS POST to `/v1/pair` with a one-use code. Codes expire after five minutes. The phone receives a random bearer token once and stores it under Android Keystore encryption. The agent stores a SHA-256 digest and a label for revocation.

Binary screen frames are `JVS1`, an unsigned big-endian 64-bit Unix-millisecond timestamp, then JPEG bytes. `stream.stats` reports target and achieved capture FPS, resolution, JPEG quality, and host bitrate. The phone separately measures displayed FPS.

Direct WebSocket auth includes the phone device ID and bearer token. The desktop checks both against the same paired-device record. Device IDs are scoped to a pairing; a token is never accepted with another phone's ID.

The relay routes `/v1/relay/{host_device_id}/host` and `/v1/relay/{host_device_id}/phone` into one temporary Durable Object room. It does not authenticate commands; the desktop agent validates the phone token after relay forwarding. Frames are protected in transit by WSS. The relay provider is in the trust boundary.
