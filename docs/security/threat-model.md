# Threat model

## Assets

- User files in explicitly approved folders.
- Desktop input session and screen contents.
- Paired phone tokens.
- Desktop provider API key and local user configuration.
- User-controlled memory, task history, and audit metadata.

## Trust boundaries

- The Android phone and desktop are paired devices; a paired token is revocable.
- The LAN is not trusted solely because it is the home Wi-Fi. Direct connections use TLS and a fingerprint users compare on the desktop.
- The optional Cloudflare relay is an external service. WSS protects each transport leg, but the relay provider can see unencrypted frames. Desktop-side authorization remains authoritative.
- AI output is untrusted. It can choose only registered tools and does not bypass desktop permissions.
- The desktop agent runs with the user's ordinary account and cannot access a login screen or obtain root privileges.

## Controls

- One-use five-minute pairing codes, random phone tokens, token digests at rest, and explicit phone revocation.
- TLS 1.2 or newer, rate-limited pairing attempts, bounded request size, timeouts, and input validation.
- Scoped file roots with symlink resolution and sensitive-path exclusions.
- Exact, expiring approval hashes for deletion and other consequential actions.
- No arbitrary shell tool, no secret capture, and no secrets in logs.
- User-only systemd service and local configuration/database permissions of `0600`.
- Task cancellation and result verification.

## Known limits

- The direct TLS certificate is self-signed; a user must compare its SHA-256 fingerprint during pairing.
- A shared relay provider is part of the transport trust boundary. Applications must not send provider keys or desktop login credentials through it.
- Hardware-dependent screen, audio, input, wake, and network behavior requires actual device testing.
