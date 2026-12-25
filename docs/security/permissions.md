# Permission policy

## User-enabled low-risk capabilities

The phone has independent switches for app/game launch, public browser use, approved-folder operations, screen view, remote input, assistant tasks, and user memory. A capability remains disabled until the user turns it on.

## Exact approval required

File deletion and package installation always require a fresh approval bound to the exact arguments. Approval requests expire and cannot be reused. Installation is limited to an exact Flathub application ID, uses the current user's Flatpak scope, requires an already configured user Flathub remote, and verifies the installed application. JARVIS does not add remotes or use `sudo`.

## Blocked

There is no arbitrary shell command tool, credential reader, hidden audio/screen capture, login-screen input, stealth persistence, or unrestricted root execution. File access explicitly blocks credential and browser-profile directories.

## Auditing and cancellation

Permission changes, app/game launch, file actions, approval responses, revocation, and Wake-on-LAN requests are audited without secrets or file contents. Running tasks can be cancelled; non-idempotent commands are not retried after uncertain connection loss.
