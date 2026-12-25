# Contributing

## Local checks

Run the desktop test suite:

```bash
PYTHONPATH=desktop python3 -m unittest discover -s desktop/tests -v
```

Run Android unit tests and build the debug APK:

```bash
cd android
./gradlew testDebugUnitTest assembleDebug
```

The GitHub Actions workflow runs both sets of checks. Hardware-specific screen, audio, remote input, game, and Wake-on-LAN checks require the actual devices and network.

## Changes

- Keep tool execution argument-based and narrowly scoped. Do not add a generic shell RPC.
- Add or update tests for protocol, permission, task, or file behavior changes.
- Keep provider credentials and paired tokens out of source, logs, issues, and screenshots.
- Update the README and relevant setup/security documents when behavior changes.
- Do not claim hardware acceptance from a build-only result.
