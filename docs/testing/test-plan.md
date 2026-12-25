# Test plan

## Automated desktop checks

- Protocol version and message validation.
- Single-use pairing and running-service pairing reload.
- Token digest storage and restrictive config permissions.
- Scoped paths, symlink escape, sensitive directories, and file operations.
- Class A grants and exact Class B approvals.
- Task state transitions and cancellation.
- Durable task history across manager restart and interrupted-task recovery.
- Input allowlists and coordinate bounds.
- Authenticated pairing-to-WebSocket RPC and envelope timestamp checks.
- Stream preset validation and rate-cap reporting.
- Exact approval requirement for package installation.
- Public URL validation and browser-fetch SSRF controls.

Run with `PYTHONPATH=desktop python3 -m unittest discover -s desktop/tests -v`.

## Android checks

- Unit tests cover direct/relay URL validation, TLS fingerprint normalization, and Wake-on-LAN packet construction.
- `./gradlew testDebugUnitTest assembleDebug` validates compile and APK packaging.
- Compose/permission/lifecycle tests require an Android emulator or phone.

## Relay checks

- `npm install --no-audit --no-fund` followed by `npm run typecheck` in `backend/relay/` validates the Cloudflare Worker source types.
- A live relay test requires deployment and separate phone/desktop network connections; it is not covered by local unit tests.

## Physical-device checks

- Pair/revoke over direct TLS.
- Pair/connect over local network and relay.
- Open an approved app, verify process state, and cancel a task.
- Approve and reject a file deletion and confirm exact path binding.
- Test 360p and 540p stream profiles, measure host CPU/actual FPS/latency/bitrate, and verify the 12 FPS low-resource default.
- Test voice permissions, interruption, and TTS on the user's phone.
- Test game discovery, launch, active window detection, and saved per-game controls with a supported game.
- Test Wake-on-LAN only after checking adapter and firmware support; confirm the agent reconnects.
- Deploy the relay, test one phone and desktop session from a different network, then revoke the phone.

No hardware-dependent result is reported as passed unless it is run on the target phone and Dell.
