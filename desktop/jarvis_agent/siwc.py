"""Sign in with ChatGPT for the local JARVIS desktop agent.

Public-client OAuth Authorization Code + PKCE. Tokens stay in the user's
0600 config directory and are never written to logs or repository files.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import socket
import threading
import time
import urllib.parse
import urllib.request
import uuid
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import aiohttp
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes


ISSUER = "https://auth.openai.com"
AUTH_URL = ISSUER + "/api/accounts/authorize"
TOKEN_URL = ISSUER + "/api/accounts/oauth/token"
JWKS_URL = ISSUER + "/.well-known/jwks.json"
RESOURCE = "https://api.openai.com/v1"
REQUIRED_SCOPES = {"openid", "profile", "email", "offline_access", "resource.invoke", "chatgpt.tokens.use.direct"}
CALLBACK_PATH = "/auth/callback"
APP_NAME = "JARVIS"


class ChatGPTAuthError(RuntimeError):
    pass


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _decode_part(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _config_dir() -> Path:
    root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")).expanduser()
    path = root / "jarvis"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


def _host_id() -> str:
    path = _config_dir() / "siwc-host-id"
    if path.exists():
        value = path.read_text(encoding="utf-8").strip()
        if value.startswith("urn:uuid:"):
            return value
    value = "urn:uuid:" + str(uuid.uuid4())
    _atomic_write(path, value + "\n")
    return value


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + "." + secrets.token_hex(6))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        os.chmod(path, 0o600)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass


def _profiles_path() -> Path:
    return _config_dir() / "chatgpt-accounts.json"


def _load_profiles() -> list[dict[str, Any]]:
    path = _profiles_path()
    if not path.exists():
        return []
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise ChatGPTAuthError("Saved ChatGPT account data is unreadable; move chatgpt-accounts.json aside and sign in again.") from None
    if not isinstance(value, list):
        raise ChatGPTAuthError("Saved ChatGPT account data has an invalid format.")
    return [x for x in value if isinstance(x, dict) and isinstance(x.get("client_id"), str)]


def _save_profiles(profiles: list[dict[str, Any]]) -> None:
    _atomic_write(_profiles_path(), json.dumps(profiles, indent=2, sort_keys=True) + "\n")


def _verify_id_token(token: str, client_id: str, nonce: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise ChatGPTAuthError("OpenAI returned a malformed ID token.")
    try:
        header = json.loads(_decode_part(parts[0]))
        claims = json.loads(_decode_part(parts[1]))
        if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
            raise ValueError("Unsupported signing algorithm")
        with urllib.request.urlopen(JWKS_URL, timeout=10) as response:
            jwks = json.loads(response.read(512_000))
        key = next((k for k in jwks.get("keys", []) if k.get("kid") == header["kid"] and k.get("kty") == "RSA"), None)
        if not key:
            raise ValueError("Signing key not found")
        n = int.from_bytes(_decode_part(key["n"]), "big")
        e = int.from_bytes(_decode_part(key["e"]), "big")
        public_key = rsa.RSAPublicNumbers(e, n).public_key()
        public_key.verify(_decode_part(parts[2]), (parts[0] + "." + parts[1]).encode(), padding.PKCS1v15(), hashes.SHA256())
    except ChatGPTAuthError:
        raise
    except Exception:
        raise ChatGPTAuthError("Could not verify OpenAI's ID-token signature.") from None
    now = int(time.time())
    aud = claims.get("aud")
    if claims.get("iss") != ISSUER or (aud != client_id and not (isinstance(aud, list) and client_id in aud)):
        raise ChatGPTAuthError("The ID token issuer or audience did not match this registration.")
    if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] <= now:
        raise ChatGPTAuthError("OpenAI returned an expired ID token.")
    if claims.get("nonce") != nonce or not isinstance(claims.get("sub"), str) or not claims["sub"]:
        raise ChatGPTAuthError("The ID token nonce or account identity did not match this sign-in.")
    return claims


def _callback_server():
    result: dict[str, Any] = {}
    done = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != CALLBACK_PATH:
                self.send_error(404)
                return
            result.update({k: v[-1] for k, v in urllib.parse.parse_qs(parsed.query).items()})
            body = b"JARVIS sign-in response received. You can close this browser tab and return to JARVIS."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            done.set()

        def log_message(self, *_args):
            return

    class LoopbackHTTPServer(HTTPServer):
        allow_reuse_address = True

    server = LoopbackHTTPServer(("127.0.0.1", 0), Handler)
    server.timeout = 0.5
    port = server.server_address[1]
    uri = f"http://127.0.0.1:{port}{CALLBACK_PATH}"

    def serve():
        deadline = time.monotonic() + 240
        while not done.is_set() and time.monotonic() < deadline:
            server.handle_request()
        if not done.is_set():
            result["error"] = "timeout"
            done.set()
        server.server_close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return uri, result, done, thread


def _post_form(data: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(TOKEN_URL, data=urllib.parse.urlencode(data).encode(), headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read(1_000_000))
    except Exception as exc:
        detail = getattr(exc, "read", lambda: b"")()
        try:
            message = json.loads(detail).get("error_description") or json.loads(detail).get("error")
        except Exception:
            message = None
        raise ChatGPTAuthError(message or f"Token exchange failed ({exc.__class__.__name__}). Start a fresh sign-in attempt.") from None
    if not isinstance(payload, dict):
        raise ChatGPTAuthError("OpenAI returned an invalid token response.")
    return payload


def sign_in() -> dict[str, Any]:
    profiles = _load_profiles()
    # Keep the first profile active for reauthorization; adding accounts can be
    # added later without changing the one-account-safe credential semantics.
    selected = profiles[0] if profiles else None
    client_id = selected["client_id"] if selected else "dynamic_agent_client"
    verifier = _b64url(secrets.token_bytes(48))
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    redirect_uri, callback, done, thread = _callback_server()
    params = {
        "client_id": client_id, "response_type": "code", "redirect_uri": redirect_uri,
        "scope": "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct",
        "resource": RESOURCE, "state": state, "nonce": nonce,
        "code_challenge_method": "S256", "code_challenge": challenge,
        "ext_agent_host_id": _host_id(),
    }
    if selected:
        if selected.get("id_token"):
            params["id_token_hint"] = selected["id_token"]
        if selected.get("email"):
            params["login_hint"] = selected["email"]
    else:
        params["agent_name_hint"] = APP_NAME
    url = AUTH_URL + "?" + urllib.parse.urlencode(params)
    if not webbrowser.open(url):
        thread.join(timeout=0.1)
        raise ChatGPTAuthError("Could not open the system browser. Open this URL manually:\n" + url)
    if not done.wait(240):
        raise ChatGPTAuthError("Sign-in timed out. Please try again.")
    thread.join(timeout=1)
    if callback.get("state") != state:
        raise ChatGPTAuthError("Sign-in state did not match. No credentials were saved.")
    if callback.get("error"):
        raise ChatGPTAuthError("Sign-in was not completed: " + callback["error"])
    code = callback.get("code")
    issued_id = callback.get("client_id") or client_id
    if not code:
        raise ChatGPTAuthError("OpenAI did not return an authorization code.")
    if selected and issued_id != selected["client_id"]:
        raise ChatGPTAuthError("OpenAI returned a different client ID; the selected account was not changed.")
    if not selected and (not callback.get("client_id") or issued_id == "dynamic_agent_client"):
        raise ChatGPTAuthError("Registration did not return an issued client ID. Please retry.")
    tokens = _post_form({
        "grant_type": "authorization_code", "client_id": issued_id, "code": code,
        "code_verifier": verifier, "redirect_uri": redirect_uri, "resource": RESOURCE,
    })
    id_token = tokens.get("id_token")
    if not isinstance(id_token, str):
        raise ChatGPTAuthError("OpenAI did not return an ID token.")
    claims = _verify_id_token(id_token, issued_id, nonce)
    subject = claims["sub"]
    if selected and (selected.get("subject") != subject or selected.get("issuer") != claims["iss"]):
        raise ChatGPTAuthError("The signed-in identity differs from the selected saved account. Existing credentials were preserved.")
    scopes = str(tokens.get("scope", "")).split()
    if not tokens.get("access_token") or not tokens.get("refresh_token"):
        raise ChatGPTAuthError("OpenAI did not return both access and refresh credentials.")
    profile = {
        "email": claims.get("email", ""), "name": claims.get("name", ""),
        "issuer": claims["iss"], "subject": subject, "client_id": issued_id,
        "ext_agent_host_id": _host_id(), "id_token": id_token,
        "access_token": tokens["access_token"], "refresh_token": tokens["refresh_token"],
        "token_type": tokens.get("token_type", "Bearer"),
        "expires_at": int(time.time()) + int(tokens.get("expires_in", 3600)),
        "scopes": scopes, "saved_at": int(time.time()),
    }
    profiles = [p for p in profiles if p.get("client_id") != issued_id]
    profiles.insert(0, profile)
    _save_profiles(profiles)
    return {"email": profile["email"], "name": profile["name"], "plan_usage": "chatgpt.tokens.use.direct" in scopes}


def active_profile() -> dict[str, Any] | None:
    profiles = _load_profiles()
    return profiles[0] if profiles else None


def plan_usage_enabled() -> bool:
    profile = active_profile()
    return bool(profile and "chatgpt.tokens.use.direct" in profile.get("scopes", []) and profile.get("access_token"))


def access_token() -> str:
    profiles = _load_profiles()
    if not profiles:
        raise ChatGPTAuthError("No ChatGPT account is connected. Run 'jarvis-agent chatgpt-sign-in'.")
    profile = profiles[0]
    if "chatgpt.tokens.use.direct" not in profile.get("scopes", []):
        raise ChatGPTAuthError("This account has not granted ChatGPT plan usage. Sign in again and enable that permission.")
    if int(profile.get("expires_at", 0)) > int(time.time()) + 60:
        return str(profile["access_token"])
    tokens = _post_form({
        "grant_type": "refresh_token", "client_id": profile["client_id"],
        "refresh_token": profile["refresh_token"], "resource": RESOURCE,
    })
    new_scopes = str(tokens.get("scope", " ".join(profile.get("scopes", [])))).split()
    if "chatgpt.tokens.use.direct" not in new_scopes:
        raise ChatGPTAuthError("Refreshed credentials no longer include ChatGPT plan usage. Reauthorize JARVIS.")
    profile.update({
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token", profile["refresh_token"]),
        "id_token": tokens.get("id_token", profile["id_token"]),
        "expires_at": int(time.time()) + int(tokens.get("expires_in", 3600)),
        "scopes": new_scopes, "saved_at": int(time.time()),
    })
    profiles[0] = profile
    _save_profiles(profiles)
    return str(profile["access_token"])


def status() -> dict[str, Any]:
    profile = active_profile()
    if not profile:
        return {"connected": False, "plan_usage": False}
    return {"connected": True, "email": profile.get("email", ""), "plan_usage": plan_usage_enabled()}
