# Architecture overview

## Components

- `android/`: Kotlin/Jetpack Compose phone client. It pairs, stores the phone token in Android Keystore, renders task state, launches games, saves per-game key/stream profiles, sends same-LAN Wake-on-LAN packets, and sends typed RPC requests.
- `desktop/jarvis_agent/`: Python user-session agent. It owns pairing, auth, permissions, tools, audit/task state, and the optional stream.
- `shared/protocol/`: JSON envelope and binary screen-frame format.
- `backend/relay/`: optional Cloudflare Durable Object WebSocket forwarder. The desktop initiates its WSS connection; the relay keeps no task or file database.

## Direct and remote sessions

Direct sessions connect to the desktop's HTTPS/WSS endpoint on the home network. The user manually checks the certificate fingerprint from the desktop when pairing. A five-minute session code is one-use and the phone receives a random device token after pairing. The agent stores only the token digest.

For use away from home, the phone and desktop connect to the optional relay over TLS. The relay only forwards WebSocket frames; the desktop still checks the token and each capability. The relay is an infrastructure trust boundary because TLS terminates at its provider. Do not put AI provider keys or desktop credentials into relay messages.

## Agent execution

`tasks.create` creates a persistent task row and schedules a bounded execution. The planner first handles deterministic status, application launch, public URL, and game-list requests. Other requests require a configured OpenAI-compatible provider. The model can call only the registered tool schemas, including scoped file work and a Flathub install that always waits for exact user approval. Each tool call re-enters the same desktop permission policy; there is no generic shell command tool. Active tasks are marked interrupted after a desktop restart.

The desktop stores task/audit metadata separately from user memory. Both are local SQLite data under `~/.config/jarvis` with restrictive file permissions. Audit retention is capped at 90 days and 10,000 events.

## Streaming

Screen capture uses Pillow's X11 `ImageGrab` path and JPEG frames, bounded by a configurable CPU rate limit. The phone offers 30 and 60 FPS targets, 360p/540p capture, and JPEG quality choices; the capture loop is capped in low-resource mode and sends measured FPS, resolution, and bitrate. Remote input is available only after `control.start` and only within the current logged-in X11 session. Game discovery includes desktop entries and Steam manifests; `wmctrl` supplies visible window metadata and the phone stores per-game keyboard and stream presets.

The initial Dell's Intel GM45 is too old for current Sunshine minimums and exposes no H.264 VA-API encode entry point in the measured environment. JARVIS does not claim Sunshine compatibility or a sustained 30/60 FPS stream there.

## Runtime and trust boundaries

The agent runs as the logged-in user, never as root. It binds to a private desktop IPv4 address (or loopback when no private route is available) with a self-signed TLS certificate and does not configure router forwarding. A user firewall may need a private-network-only rule for local phone access. Public access needs a private overlay or the optional authenticated outbound relay; the included Cloudflare worker has not been deployed.

The local AI provider URL and model are desktop-side config values. `JARVIS_AI_API_KEY` is set only in the user service environment. The key is never written into the Android project, agent config, or audit log.
