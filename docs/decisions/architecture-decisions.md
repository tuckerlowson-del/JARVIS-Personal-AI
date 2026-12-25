# Architecture decisions

## ADR 001: Local-first desktop agent

The desktop agent runs as a user process and handles status, permissions, system tools, file scope, and task execution locally. This reduces relay load and keeps provider credentials off the phone.

## ADR 002: Versioned WebSocket RPC

Android and desktop use one versioned WebSocket RPC channel for commands, task updates, approvals, and stream telemetry. Direct connections use TLS. The relay forwards authenticated sessions but does not own task state.

## ADR 003: Explicit execution policy

Tools declare whether they are read-only, pre-approved, approval-gated, or blocked. The desktop agent checks this policy before execution and binds approvals to a hash of the exact action and arguments.

## ADR 004: Low-resource stream fallback

The GM45-era graphics and Core 2 Duo do not meet Sunshine's current documented Linux minimum. The initial custom stream path captures at bounded resolution and uses JPEG frames over the authenticated session. Target and achieved frame rates remain separate.

## ADR 005: User-controlled AI and memory

AI is optional and configured on the desktop. User memory is separate from task/audit history and can be listed, edited, exported, and deleted.
