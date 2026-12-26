"""Command-line setup, pairing, diagnostics, and agent startup."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any

from .audit import AuditStore
from .capabilities import discover_capabilities
from .config import AgentConfig, config_path
from .security import issue_pairing_code
from .server import certificate_fingerprint, ensure_tls_certificate, run_server


def doctor(config: AgentConfig) -> int:
    report = discover_capabilities()
    report["config_path"] = str(config_path())
    report["config_permissions_octal"] = oct(config_path().stat().st_mode & 0o777) if config_path().exists() else "not created"
    report["agent_user"] = os.environ.get("USER", "unknown")
    report["bind_host"] = config.bind_host
    report["approved_directories"] = config.approved_directories
    report["granted_capabilities"] = sorted(config.capabilities)
    report["pairing_devices"] = len(config.paired_devices)
    report["tls_certificate_fingerprint"] = certificate_fingerprint(ensure_tls_certificate(config)[0])
    print(json.dumps(report, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jarvis-agent", description="JARVIS Linux desktop agent")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="run the TLS desktop agent in this user session")
    sub.add_parser("pair", help="create a single-use Android pairing code")
    sub.add_parser("doctor", help="report available desktop capabilities")
    sub.add_parser("chatgpt-sign-in", help="connect a ChatGPT account for eligible plan-powered AI requests")
    sub.add_parser("chatgpt-status", help="show the connected ChatGPT account and plan permission")
    sub.add_parser("chatgpt-sign-out", help="disconnect the saved ChatGPT account locally")
    wol = sub.add_parser("set-wol", help="configure a Wake-on-LAN target after hardware checks")
    wol.add_argument("mac", help="target network adapter MAC address")
    wol.add_argument("--broadcast", default="255.255.255.255", help="broadcast address on the home network")
    roots = sub.add_parser("set-file-roots", help="set the user-approved file folders")
    roots.add_argument("paths", nargs="+", help="existing folders to allow")
    relay = sub.add_parser("set-relay", help="enable the outbound WSS relay")
    relay.add_argument("url", help="relay origin, for example wss://jarvis-relay.example.workers.dev")
    relay.add_argument("--disable", action="store_true", help="disable the relay without removing its URL")
    bind = sub.add_parser("set-bind", help="set the private address used for direct phone connections")
    bind.add_argument("address", help="private desktop IP address, or 127.0.0.1 to disable LAN access")
    ai = sub.add_parser("set-ai", help="configure an OpenAI-compatible provider URL and model")
    ai.add_argument("base_url", help="provider API base URL, such as https://api.example/v1")
    ai.add_argument("model", help="provider model identifier")
    revoke = sub.add_parser("revoke-device", help="revoke a paired phone locally")
    revoke.add_argument("device_id")
    args = parser.parse_args(argv)
    config = AgentConfig.load()

    if args.command == "pair":
        code = issue_pairing_code(config)
        cert, _ = ensure_tls_certificate(config)
        print("One-time JARVIS pairing code (expires in five minutes):")
        print(code)
        print("TLS certificate SHA-256 fingerprint:")
        print(certificate_fingerprint(cert))
        print("Enter these values in JARVIS on the phone. The code is single use.")
        return 0
    if args.command == "doctor":
        return doctor(config)
    if args.command == "chatgpt-sign-in":
        from .siwc import sign_in
        try:
            result = sign_in()
        except Exception as exc:
            print(f"ChatGPT sign-in failed: {exc}", file=sys.stderr)
            return 1
        print("Connected to ChatGPT as " + (result.get("email") or "your account"))
        print("ChatGPT plan usage: " + ("enabled" if result.get("plan_usage") else "not granted; sign in again and enable the permission"))
        return 0
    if args.command == "chatgpt-status":
        from .siwc import status
        result = status()
        print(json.dumps(result, indent=2))
        return 0 if result.get("connected") else 1
    if args.command == "chatgpt-sign-out":
        from .siwc import _save_profiles
        _save_profiles([])
        print("The saved ChatGPT account was disconnected from this device.")
        return 0
    if args.command == "run":
        overlay = None
        if os.environ.get("DISPLAY") and shutil.which("xdotool"):
            try:
                overlay = subprocess.Popen(
                    [sys.executable, "-m", "jarvis_agent.overlay"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, start_new_session=True,
                )
            except OSError:
                overlay = None
        try:
            asyncio.run(run_server(config))
        except KeyboardInterrupt:
            pass
        finally:
            if overlay and overlay.poll() is None:
                overlay.terminate()
                try:
                    overlay.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    overlay.kill()
        return 0
    if args.command == "set-wol":
        mac = args.mac.upper()
        if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", mac):
            print("Invalid MAC address", file=sys.stderr)
            return 2
        config.wol_mac = mac
        config.wol_broadcast = args.broadcast
        config.capabilities.add("wol.send")
        config.save()
        print("Wake-on-LAN configured. No BIOS or network setting was changed.")
        return 0
    if args.command == "set-file-roots":
        paths = [str(Path(value).expanduser().resolve()) for value in args.paths]
        if any(not Path(value).is_dir() for value in paths):
            print("Every approved root must already be a directory", file=sys.stderr)
            return 2
        config.approved_directories = paths
        config.save()
        print("Approved file roots updated.")
        return 0
    if args.command == "set-relay":
        if args.disable:
            config.relay_enabled = False
            config.save()
            print("Outbound relay disabled.")
            return 0
        from .relay import RelayClient
        try:
            RelayClient(args.url, config.device_id, lambda _socket: asyncio.sleep(0))
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        config.relay_url = args.url.rstrip("/")
        config.relay_enabled = True
        config.save()
        print("Relay origin saved. Restart the JARVIS agent to connect.")
        return 0
    if args.command == "set-bind":
        import ipaddress
        try:
            address = ipaddress.ip_address(args.address)
        except ValueError:
            print("Enter a literal IPv4 or IPv6 address", file=sys.stderr)
            return 2
        if address.is_unspecified or address.is_multicast or address.is_link_local or not (address.is_private or address.is_loopback):
            print("JARVIS only binds to a private or loopback address", file=sys.stderr)
            return 2
        config.bind_host = str(address)
        config.save()
        print(f"Direct connection bind address saved as {address}. Restart the agent to apply it.")
        return 0
    if args.command == "set-ai":
        parsed = urllib.parse.urlsplit(args.base_url)
        local_names = {"localhost", "127.0.0.1", "::1"}
        if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            print("Provider URL must be HTTPS, or HTTP on localhost, without credentials/query/fragment", file=sys.stderr)
            return 2
        if parsed.scheme == "http" and parsed.hostname not in local_names:
            print("A remote provider must use HTTPS", file=sys.stderr)
            return 2
        if not args.model.strip() or len(args.model) > 128:
            print("Model name must be 1 to 128 characters", file=sys.stderr)
            return 2
        config.ai_base_url = args.base_url.rstrip("/")
        config.ai_model = args.model.strip()
        config.save()
        print("Provider URL and model saved. Set JARVIS_AI_API_KEY in the user service environment; the key is not stored in agent config. Restart the service to apply the provider settings.")
        return 0
    if args.command == "revoke-device":
        if args.device_id not in config.paired_devices:
            print("Paired device not found", file=sys.stderr)
            return 2
        del config.paired_devices[args.device_id]
        config.save()
        AuditStore(config_path().parent / "jarvis.sqlite3").record("security", "device_revoke", "success", {"device_id": args.device_id})
        print("Paired device revoked.")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
