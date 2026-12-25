# Linux Mint setup

The agent targets the logged-in X11 desktop. It uses Python 3, OpenSSL for a local TLS certificate, and optional X11/Pulse integrations. The setup script creates a user virtual environment and a systemd user service; it does not run `sudo` or install system packages. On first setup, the agent binds to the private IPv4 address selected by the default route. If no private address is available it binds to loopback, and it never selects a public address.

```bash
cd desktop
./scripts/install.sh
./scripts/jarvis-agent doctor
./scripts/jarvis-agent pair
```

The service is user-scoped. It does not run on the secure login screen. Direct phone access requires a firewall rule limited to the private LAN if the host firewall blocks the configured port. Do not create public router forwarding.

Optional local configuration:

```bash
./scripts/jarvis-agent set-file-roots "$HOME/Documents" "$HOME/Downloads"
./scripts/jarvis-agent set-wol AA:BB:CC:DD:EE:FF --broadcast 192.168.1.255
./scripts/jarvis-agent set-relay wss://your-relay-host.example
./scripts/jarvis-agent set-bind 192.168.1.20
```

Wake-on-LAN must be explicitly configured after checking firmware and adapter support. The command does not modify BIOS or network settings.

To remove the service without deleting configuration or audit history:

```bash
./scripts/uninstall.sh
```
