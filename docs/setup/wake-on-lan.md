# Wake-on-LAN

The Android Settings screen can send a standard magic packet from the phone on the same local network as the Dell. Enter the laptop Ethernet adapter's MAC address and the LAN broadcast address (or `255.255.255.255`). The app then attempts to reconnect so the connected state can confirm the Dell came back online. With the current target SDK 36, Android's `INTERNET` permission grants local-network access; a future target SDK 37 build will need the Android 17 local-network permission flow ([Android local network permission](https://developer.android.com/privacy-and-security/local-network-permission)).

Wake-on-LAN depends on the adapter, firmware settings, power state, and network. JARVIS does not change BIOS or network settings. A sent packet is not proof the PC woke; the desktop agent's next authenticated connection is the confirmation.

The phone-side packet only works while the phone is on the target LAN. Waking the Dell from away from home requires an always-on, trusted device or router feature on that LAN; the optional Cloudflare relay cannot send LAN UDP packets and is not a Wake-on-LAN gateway.

The desktop `set-wol` command is for sending a packet to another configured network target while the desktop agent is already running:

```bash
./scripts/jarvis-agent set-wol AA:BB:CC:DD:EE:FF --broadcast 192.168.1.255
```
