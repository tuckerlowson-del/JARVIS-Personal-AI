# Implementation plan and audit

## Audit

- Existing repository: [tuckerlowson-del/JARVIS-Personal-AI](https://github.com/tuckerlowson-del/JARVIS-Personal-AI), confirmed through the connected GitHub account. It was empty when inspected; no existing code or history was overwritten.
- Workspace was an empty local Git repository, connected to the existing remote on branch `main`.
- Target host detected as Linux Mint 27 Xfce/X11, Dell Inspiron 1545, Intel Core 2 Duo T6600, Intel Mobile 4 Series / GM45 graphics, and roughly 3 GiB RAM.
- Python 3, X11, `xdotool`, `wmctrl`, FFmpeg, PulseAudio/PipeWire, Pillow, psutil, aiohttp, and cryptography are available.
- Java/JDK, Gradle, Android SDK, and `adb` are unavailable locally. Gradle wrapper files are now checked in; Android validation is delegated to the GitHub Actions build.
- The available graphics adapter has no H.264 VA-API encode entry point. JARVIS uses CPU JPEG frames and reports achieved FPS rather than claiming target performance.
- The connected Cloudflare account has no JARVIS relay worker. Relay source is implemented; deployment and remote-network acceptance remain open.

## Decisions

1. Keep the always-running desktop agent on Python asyncio and low-dependency adapters.
2. Use TLS WebSockets, a pinned direct certificate, one-use pairing, phone identity, timestamped versioned envelopes, and server-side authorization.
3. Bind the direct server to a private desktop address; fall back to loopback when no private IPv4 route exists.
4. Make the desktop authoritative for file roots, permissions, approval digests, task state, and device revocation.
5. Use deterministic tools for common requests and a configurable OpenAI-compatible provider for bounded tool calls. Provider credentials remain in the desktop service environment.
6. Use X11 JPEG fallback with selectable 30/60 FPS targets, 360p/540p presets, quality selection, and measured telemetry. Low-resource capture remains capped at 12 FPS by default.
7. Keep Wake-on-LAN on the phone for same-LAN wake packets. Remote wake while the PC is off requires an always-on LAN gateway, which this app does not supply.
8. Keep relay deployment distinct from implementation. The Cloudflare relay source needs an endpoint and account validation before remote phone pairing can be accepted.

## Phase status

| Phase | Code status | Acceptance status |
| --- | --- | --- |
| 0 · Repository audit and architecture | Complete; existing empty repository, hardware, toolchain, plan, and decisions documented | Audit complete |
| 1 · Working foundation | Complete: shared schema, Python agent, Android app shell, pairing, identity, heartbeat, status, capability discovery, Gradle wrapper, and tests | Desktop pairing/auth/RPC tests pass; real phone-to-Dell pairing awaits Android build and physical devices |
| 2 · Safe remote control | Complete: app/game discovery and launch, scoped files, mouse/keyboard controls, task cancel/history, capability policy, exact approvals, verification, and audit | Local protocol/file/task/permission tests pass; phone-driven app launch is untested |
| 3 · Live view | Complete: X11 JPEG stream, 30/60 targets, resolution/quality choices, real telemetry, input, audio path | No phone or remote-network FPS/audio benchmark; target Dell is low-resource and capped by default |
| 4 · Voice | Complete: push-to-talk Android recognition, Android TTS, speak/stop behavior, status notifications | Phone microphone, TTS engine, and audio tests await a device; no separate neural TTS provider |
| 5 · AI orchestrator | Complete: provider interface, registered tool schemas, bounded loop, per-tool authorization, verification, cancel, persistent user memory | Provider calls require user credentials and were not exercised |
| 6 · Browser, files, system tools | Complete: public browser open/fetch, scoped files, system status/diagnostics, exact-approved Flathub install, task notifications | File and permission tests pass; live browser/package install and background notification behavior untested |
| 7 · Gaming | Complete: Steam/Desktop discovery, launch, X11 window detection, per-game key maps, and stream presets | No supported game installed or tested on the Dell |
| 8 · Power and polish | Complete in code: same-LAN phone Wake-on-LAN, reconnect backoff, private bind, diagnostics, Linux archive/checksum, Android CI workflow, and security docs | GitHub Actions run 8 passed all desktop, Android, and relay jobs; Wake support, physical reconnect, relay deployment, and performance acceptance remain open |

## Verification completed locally

- `PYTHONPATH=desktop python3 -m unittest discover -s desktop/tests -v` — 25 tests pass.
- `python3 -m compileall -q desktop/jarvis_agent` — pass.
- `./desktop/scripts/build-release.sh` — creates a Linux agent tarball and SHA-256 file.
- `git diff --check` — pass.
- This host has no JDK or Android SDK, so the Android build ran in GitHub Actions. Run 8 passed Android unit tests and debug APK assembly; the debug APK artifact is available from [the run](https://github.com/tuckerlowson-del/JARVIS-Personal-AI/actions/runs/51863487327).

## Remaining end-to-end checks

1. Build and install the Android APK on the user's phone.
2. Pair the phone to the Dell, verify device revocation, and launch a harmless enabled application.
3. Test view/input/audio on the Dell and record actual resolution, FPS, bitrate, CPU, and memory.
4. Test a supported installed game and per-game controls.
5. Confirm adapter and firmware Wake-on-LAN support and observe a successful wake/reconnect.
6. Deploy the optional Cloudflare worker, configure the same relay URL on phone and desktop, and verify away-from-home WSS.

No router forwarding or firmware changes are part of this implementation.
