# Security policy

## Reporting

Do not post provider keys, pairing tokens, personal files, or screen captures in a public issue. Report a suspected security problem privately to the repository owner through the contact method listed on the GitHub profile.

## Supported protections

The desktop agent binds to a private IPv4 address or loopback, uses TLS with a phone-verified certificate fingerprint for direct sessions, issues one-use pairing codes, and stores token digests. Permissions and exact approvals are enforced by the desktop process. The agent does not expose arbitrary shell commands or run as root.

The optional hosted relay is a transport trust boundary: TLS terminates there and the provider can inspect forwarded frames. Do not send provider API keys or desktop login credentials through it.

## Current limits

This project is an early implementation. Do not expose the agent through public router forwarding. Hardware and end-to-end acceptance tests listed in the README have not all been performed.
