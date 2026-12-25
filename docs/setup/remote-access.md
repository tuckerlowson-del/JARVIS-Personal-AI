# Secure remote access

Direct IP access is intended for the same private network. The direct agent binds to a private address and uses TLS certificate pinning. For use away from home, use a private overlay network or deploy the Cloudflare Durable Object relay in `backend/relay/`. The relay source exists but has not been deployed or tested. It is a TLS WebSocket forwarder and does not create a public desktop-control port. The desktop has to be online and connected to the relay.

No router port-forwarding is required. Keep phone tokens secret, revoke a lost phone in Settings, and do not put provider API keys into the relay or Android app. The relay provider can inspect frame contents at its TLS endpoint, so it is part of the trust boundary.

The app connects by WSS to the relay's `/v1/relay/{host_device_id}/phone` route. The agent connects outbound to the matching `/host` route. Configure the same relay origin in Android Settings and on the desktop with `jarvis-agent set-relay`. The relay does not wake a sleeping PC or route LAN broadcast packets.
