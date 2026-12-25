"""Deterministic-first planner with a bounded OpenAI-compatible tool loop."""

from __future__ import annotations

import asyncio
import json
import re
import urllib.parse
from typing import Any, Awaitable, Callable

from .applications import discover_applications, discover_games
from .provider import OpenAICompatibleProvider, ProviderUnavailable

TOOL_SPECS = [
    {"type": "function", "function": {"name": "system_status", "description": "Read CPU, RAM, disk, network, battery, and temperatures.", "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {"name": "launch_application", "description": "Launch an application selected from the installed applications list.", "parameters": {"type": "object", "properties": {"app_id": {"type": "string"}}, "required": ["app_id"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "launch_game", "description": "Launch an installed game selected from the game list.", "parameters": {"type": "object", "properties": {"game_id": {"type": "string"}}, "required": ["game_id"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "open_public_url", "description": "Open a public HTTP or HTTPS URL in the desktop browser.", "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "search_approved_files", "description": "Search filenames within configured approved folders.", "parameters": {"type": "object", "properties": {"root": {"type": "string"}, "query": {"type": "string"}}, "required": ["root", "query"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "read_approved_text_file", "description": "Read ordinary text in an approved folder. Never access credentials, browser profiles, or system files.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "create_approved_text_file", "description": "Create a plain text file in an approved folder.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"], "additionalProperties": False}}},
    {"type": "function", "function": {"name": "install_flathub_app", "description": "Install an exact Flathub application ID in the current user's account. This always needs the user's exact approval.", "parameters": {"type": "object", "properties": {"package_id": {"type": "string"}}, "required": ["package_id"], "additionalProperties": False}}},
]
TOOL_METHOD = {
    "system_status": ("system.status", lambda args: args),
    "launch_application": ("apps.launch", lambda args: {"app_id": args.get("app_id", "")}),
    "launch_game": ("games.launch", lambda args: {"game_id": args.get("game_id", "")}),
    "open_public_url": ("browser.open", lambda args: {"url": args.get("url", "")}),
    "search_approved_files": ("files.search", lambda args: {"root": args.get("root", ""), "query": args.get("query", "")}),
    "read_approved_text_file": ("files.read", lambda args: {"path": args.get("path", "")}),
    "create_approved_text_file": ("files.create", lambda args: {"path": args.get("path", ""), "content": args.get("content", "")}),
    "install_flathub_app": ("system.package_install", lambda args: {"package_id": args.get("package_id", "")}),
}


class Orchestrator:
    def __init__(self, provider: OpenAICompatibleProvider, dispatch: Callable[[str, dict[str, Any]], Awaitable[Any]]) -> None:
        self.provider = provider
        self.dispatch = dispatch

    async def handle(self, text: str, cancelled: asyncio.Event) -> dict[str, Any]:
        deterministic = await self._deterministic(text)
        if deterministic is not None:
            return deterministic
        if not self.provider.configured:
            raise ProviderUnavailable("That request needs an AI provider. Configure JARVIS_AI_API_KEY on the desktop, or try 'status', 'open <application>', or 'open https://…'.")
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": (
                "You are JARVIS, a personal Linux desktop assistant. Use only the provided tools. "
                "Do not claim an action succeeded until its tool result confirms it. Do not request arbitrary shell commands, secrets, credentials, or protected files. "
                "Ask the user for missing details instead of guessing destructive actions. Keep each plan bounded to at most four tool calls."
            )},
            {"role": "user", "content": text},
        ]
        tool_history: list[dict[str, Any]] = []
        for _ in range(4):
            if cancelled.is_set():
                raise asyncio.CancelledError
            message = await self.provider.chat(messages, TOOL_SPECS)
            calls = message.get("tool_calls") or []
            content = message.get("content")
            if not calls:
                return {"message": content or "The provider returned no text.", "tool_results": tool_history, "verified": bool(tool_history)}
            messages.append({"role": "assistant", "content": content, "tool_calls": calls})
            for call in calls:
                if cancelled.is_set():
                    raise asyncio.CancelledError
                function = call.get("function", {})
                name = function.get("name")
                if name not in TOOL_METHOD:
                    raise ProviderUnavailable("The AI provider requested an unknown tool")
                try:
                    arguments = json.loads(function.get("arguments", "{}"))
                except json.JSONDecodeError:
                    raise ProviderUnavailable("The AI provider returned invalid tool arguments") from None
                if not isinstance(arguments, dict):
                    raise ProviderUnavailable("The AI provider returned invalid tool arguments")
                method, transform = TOOL_METHOD[name]
                result = await self.dispatch(method, transform(arguments))
                tool_history.append({"tool": name, "result": result})
                messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": json.dumps(result, ensure_ascii=False)[:12000]})
        return {"message": "I stopped after the four-step task limit. Here are the verified tool results.", "tool_results": tool_history, "verified": bool(tool_history), "limit_reached": True}

    async def _deterministic(self, text: str) -> dict[str, Any] | None:
        normalized = text.strip()
        lower = normalized.casefold()
        if lower in {"status", "pc status", "computer status", "how is my pc", "how is my computer"}:
            result = await self.dispatch("system.status", {})
            return {"message": "Here is the current desktop status.", "tool_results": [{"tool": "system.status", "result": result}], "verified": True}
        match = re.fullmatch(r"(?:open|launch|start)\s+(.+)", normalized, flags=re.IGNORECASE)
        if match:
            name = match.group(1).strip()
            if name.startswith(("http://", "https://")):
                result = await self.dispatch("browser.open", {"url": name})
                return {"message": "I opened the URL in the desktop browser." if result.get("opened") else "The browser did not confirm the URL opened.", "tool_results": [{"tool": "browser.open", "result": result}], "verified": bool(result.get("opened"))}
            items = discover_applications()
            exact = [item for item in items if item["name"].casefold() == name.casefold() or item["id"].removesuffix(".desktop").casefold() == name.casefold()]
            matches = exact or [item for item in items if name.casefold() in item["name"].casefold()]
            if len(matches) == 1:
                result = await self.dispatch("apps.launch", {"app_id": matches[0]["id"]})
                return {"message": f"Started {result.get('name', name)}." if result.get("started") else "The application did not confirm it started.", "tool_results": [{"tool": "apps.launch", "result": result}], "verified": bool(result.get("started"))}
            if len(matches) > 1:
                return {"message": "Several installed applications match. Choose one by its exact name.", "choices": [{"id": item["id"], "name": item["name"]} for item in matches[:10]], "verified": False}
        if lower in {"list games", "show my games", "what games are installed"}:
            return {"message": "Installed games found on this desktop.", "games": discover_games(), "verified": True}
        return None
