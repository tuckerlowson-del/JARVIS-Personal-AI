# JARVIS Personal AI

JARVIS connects an Android phone to a Linux desktop. The Android app provides chat, voice, approvals, status, game controls, and remote viewing. A user-level Python agent owns desktop access, permissions, task execution, and local history.

Repository: <https://github.com/tuckerlowson-del/JARVIS-Personal-AI>

## Current status

Implementation now spans all eight phases in the build brief. All 25 desktop unit and protocol tests pass, the Linux release archive builds, and GitHub Actions run 8 passed desktop tests, Android tests and APK assembly, and relay typechecking. The debug APK is available from the [CI run](https://github.com/tuckerlowson-del/JARVIS-Personal-AI/actions/runs/51863487327). No Android phone or sleeping Dell was available for physical acceptance.

The target Dell is a constrained Core 2 Duo T6600 system with Intel Mobile 4 Series / GM45 graphics and roughly 3 GiB RAM. The available environment reports no H.264 VA-API encoder. JARVIS uses a CPU JPEG/X11 path and reports measured FPS. The 30 and 60 FPS choices are targets; this hardware is currently capped at 12 capture FPS by default.

## Feature matrix

| Area | Implementation | Verification and limits |
| --- | --- | --- |
| Pairing and identity | Five-minute one-use code, private-IP TLS listener, fingerprint-pinned phone, device ID plus token, revocation, heartbeat | Desktop pairing/auth/RPC tests pass; phone-to-Dell pairing remains untested |
| Status and capabilities | CPU, memory, disk, network, temperatures when available, display, audio sources, encoder and Wake-on-LAN detection | Unit/runtime paths are implemented; actual phone display is not tested |
| Apps and games | Desktop entry and Steam discovery, launch, visible X11 windows, per-game key maps and stream presets | No game or harmless app launch was tested on the Dell |
| Remote input | Explicit X11 control session, click, pointer move, scroll, bounded text and key input | Requires logged-in X11 and enabled `input.control`; physical test pending |
| Screen and audio | JPEG screen stream with resolution/quality controls and FPS/bitrate telemetry; optional Pulse monitor PCM audio | 30/60 FPS targets are capped by host rate; no phone/network benchmark was possible |
| Voice | Push-to-talk Android speech recognition, Android TTS, stop-speaking action | Uses the Android recognition service and installed TTS engine; no neural TTS provider is included; phone test pending |
| Assistant and memory | Deterministic common requests, OpenAI-compatible provider tool loop, four-call task bound, cancellation, verification, durable history and user-controlled memory | Provider credentials and live provider calls were not available to test |
| Browser, files and installation | Public URL open/fetch, approved-root file operations, sensitive path blocking, exact delete approval, user-scoped Flathub installation after exact approval | Local file and permission tests pass; live browser and package install were not run |
| Notifications | Android task notifications when notification permission is granted and the app process is alive | No always-on Android foreground service; keep JARVIS open for live sessions |
| Wake-on-LAN | Phone sends a magic packet on the same LAN and then attempts reconnect; desktop CLI can wake another configured host | Firmware and adapter support remain untested. Waking the Dell from away from home needs an always-on LAN gateway |
| Remote access | Optional Cloudflare Durable Object WSS relay source; desktop connects outbound; no router forwarding | Relay is not deployed or tested. Direct access is for the private LAN |
| Build and packaging | Gradle wrapper and Android CI build; Python checks and Linux tarball with SHA-256 | CI run 8 passed desktop, Android, and relay jobs; debug APK artifact is available from the run |

## Architecture

```mermaid
flowchart LR
  Phone[Android JARVIS app]
  Agent[Linux desktop agent]
  Relay[Optional Cloudflare WebSocket relay]
  AI[Configured AI provider]
  Phone -->|TLS WebSocket: commands, approvals, status| Agent
  Phone -->|WSS when away from LAN| Relay
  Agent -->|outbound WSS| Relay
  Agent -->|provider key stays on desktop| AI
```

The desktop agent is authoritative for device auth, permissions, file scope, approvals, and task state. The AI provider receives only the request and tool data needed for a task. It cannot call a shell tool. The relay forwards frames but does not store task history, file contents, or provider credentials; the relay provider can inspect forwarded frames at its TLS endpoint.

## Requirements

- Linux Mint 27 or compatible Linux, with a logged-in X11 session for screen and input control.
- Python 3.11 or newer. Python modules are listed in `desktop/requirements.txt`; optional X11, audio, and diagnostics tools are reported by `doctor`.
- Android Studio, JDK 17, Android SDK Platform 36, and an Android 8.0 / API 26 or newer phone.
- Direct pairing needs the phone and desktop on a reachable private network. Remote use needs a deployed relay or a private overlay network.

## Quick start

### Desktop agent

```bash
cd desktop
./scripts/install.sh
./scripts/jarvis-agent doctor
./scripts/jarvis-agent pair
```

The install script starts a user-level systemd service. `pair` prints the one-use code and TLS SHA-256 fingerprint. Enter the desktop's private IP, fingerprint, code, and phone name under Android Settings. The agent binds to a private IPv4 selected from the default route; `set-bind` can change it.

For foreground development instead of installing the service:

```bash
cd desktop
PYTHONPATH=. python3 -m jarvis_agent run
```

### Android app

Open `android/` in Android Studio, sync Gradle, and run the `app` configuration on a phone. Pair in Settings. Enable only the capabilities you want; task creation, app/game launch, file tools, screen view, and input control start disabled. Enable `tasks.create` to use Assistant.

### AI provider

Set the provider URL and model locally, then set the key only in the user service environment:

```bash
./scripts/jarvis-agent set-ai https://api.openai.com/v1 gpt-4.1-mini
systemctl --user edit jarvis-desktop.service
```

Add `Environment=JARVIS_AI_API_KEY=...` in the user service drop-in, then run `chmod 600 ~/.config/systemd/user/jarvis-desktop.service.d/override.conf`, `systemctl --user daemon-reload`, and `systemctl --user restart jarvis-desktop.service`. The key is not stored in JARVIS config, the APK, or the repository. Deterministic status, app, URL, and game-list requests can work without provider credentials.

### Wake-on-LAN

In Android Settings, enter the Dell Ethernet MAC and local broadcast address, then tap **Send wake packet** while the phone is on the same LAN. JARVIS attempts to reconnect after sending; only a live agent connection confirms the Dell woke. See [Wake-on-LAN setup](docs/setup/wake-on-lan.md) for the away-from-home limit.

## Build and verification

Run desktop tests and build the distributable archive:

```bash
PYTHONPATH=desktop python3 -m unittest discover -s desktop/tests -v
./desktop/scripts/build-release.sh
```

The archive and SHA-256 file are written under `desktop/dist/`.

Build Android tests and the debug APK:

```bash
cd android
./gradlew --no-daemon testDebugUnitTest assembleDebug
```

GitHub Actions run 8 passed desktop tests, created the Linux archive, tested Android URL and Wake-on-LAN helpers, assembled a debug APK artifact, and typechecked the Cloudflare Worker. Hardware-dependent voice, input, streaming, game, and wake tests still require the actual phone and Dell.

## Security model

- The agent runs as the logged-in user and binds only to a private or loopback address. Do not create public router forwarding.
- Direct connections use TLS 1.2+ with the phone checking the certificate fingerprint entered from the desktop.
- Pairing codes expire in five minutes and are single-use. The phone token is encrypted with Android Keystore; the desktop stores only its digest. A paired phone can be revoked.
- All request envelopes are bounded, timestamped, correlated, and checked for unsupported fields.
- Every action passes through desktop-side capability checks. File deletion and package installation use an expiring approval bound to exact arguments.
- File tools stay under configured roots and block sensitive stores. No arbitrary shell tool or root execution is exposed.
- Provider keys stay in desktop-side environment configuration. The relay is a transport trust boundary.

See [the threat model](docs/security/threat-model.md), [permission policy](docs/security/permissions.md), and [security reporting](SECURITY.md).

## Documentation

- [Architecture](docs/architecture/overview.md) and [wire protocol](docs/architecture/protocol.md)
- [Linux setup](docs/setup/linux-mint.md), [Android setup](docs/setup/android.md), and [remote access](docs/setup/remote-access.md)
- [Wake-on-LAN](docs/setup/wake-on-lan.md)
- [Test plan](docs/testing/test-plan.md) and [implementation status](docs/implementation-plan.md)
- [Contributing](CONTRIBUTING.md)

## Roadmap and acceptance

All eight phases have implementation paths in this repository. The remaining work is to install the Android app on the user's phone, pair it with the Dell, measure actual stream and audio performance, test a supported game, confirm Wake-on-LAN, and deploy and test the remote relay. These are device and network validations—not claims that hardware acceptance has already passed.

## Troubleshooting

- If direct pairing fails, verify the private IP and certificate fingerprint printed by the agent. The configured bind address is shown by `jarvis-agent doctor`.
- If screen capture is unavailable, run `jarvis-agent doctor` from the logged-in graphical session and check `DISPLAY`, X11, and the `xrandr` report.
- If remote input is denied, enable `input.control`, start the explicit control session, and confirm `xdotool` is installed.
- If the stream is slow, reduce the capture resolution and JPEG quality. Read the actual FPS and bitrate before choosing a higher target.
- If AI tasks fail, verify the user service drop-in and key environment, then run `systemctl --user restart jarvis-desktop.service`.
- For away-from-home use, deploy/configure the WSS relay. It cannot wake the PC over the home LAN while that PC is off.

## License

No license has been selected. Until a license is added, this repository does not grant permission to redistribute the code.
