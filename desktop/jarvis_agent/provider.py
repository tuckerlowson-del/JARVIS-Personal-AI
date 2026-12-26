"""OpenAI-compatible API-key provider and Sign in with ChatGPT Responses adapter."""
from __future__ import annotations

import json
import os
from typing import Any

import aiohttp

from . import siwc


class ProviderUnavailable(RuntimeError):
    pass


class OpenAICompatibleProvider:
    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model

    @property
    def configured(self) -> bool:
        return bool(os.environ.get("JARVIS_AI_API_KEY")) or siwc.plan_usage_enabled()

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        if siwc.plan_usage_enabled() and not os.environ.get("JARVIS_AI_API_KEY"):
            return await self._responses_chat(messages, tools)
        key = os.environ.get("JARVIS_AI_API_KEY")
        if not key:
            raise ProviderUnavailable("Connect ChatGPT with 'jarvis-agent chatgpt-sign-in', or configure JARVIS_AI_API_KEY.")
        timeout = aiohttp.ClientTimeout(total=45, connect=8)
        payload: dict[str, Any] = {"model": self.model, "messages": messages, "temperature": 0.2}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        try:
            async with aiohttp.ClientSession(timeout=timeout, trust_env=False) as session:
                async with session.post(self.base_url + "/chat/completions", json=payload, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}) as response:
                    if response.status >= 400:
                        raise ProviderUnavailable(f"AI provider returned HTTP {response.status}")
                    result = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as exc:
            raise ProviderUnavailable(f"AI provider connection failed: {exc.__class__.__name__}") from None
        choices = result.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ProviderUnavailable("AI provider returned an invalid response")
        message = choices[0].get("message")
        if not isinstance(message, dict):
            raise ProviderUnavailable("AI provider returned no assistant message")
        return message

    async def _responses_chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        token = await __import__("asyncio").to_thread(siwc.access_token)
        instructions = "\n".join(str(m.get("content", "")) for m in messages if m.get("role") == "system")
        input_items: list[dict[str, Any]] = []
        for item in messages:
            role = item.get("role")
            if role in {"system"}:
                continue
            if role in {"user", "assistant"}:
                content = item.get("content")
                if content:
                    input_items.append({"role": role, "content": content})
                for call in item.get("tool_calls", []) or []:
                    fn = call.get("function", {})
                    input_items.append({"type": "function_call", "call_id": call.get("id", ""), "name": fn.get("name", ""), "arguments": fn.get("arguments", "{}")})
            elif role == "tool":
                input_items.append({"type": "function_call_output", "call_id": item.get("tool_call_id", ""), "output": str(item.get("content", ""))})
        payload: dict[str, Any] = {"model": self.model, "input": input_items, "store": False, "stream": True}
        if instructions:
            payload["instructions"] = instructions
        if tools:
            payload["tools"] = [{"type": "function", "name": t["function"]["name"], "description": t["function"].get("description", ""), "parameters": t["function"].get("parameters", {"type": "object", "properties": {}}), "strict": False} for t in tools]
        timeout = aiohttp.ClientTimeout(total=90, connect=10)
        output_text: list[str] = []
        calls: list[dict[str, Any]] = []
        current: dict[str, Any] | None = None
        try:
            async with aiohttp.ClientSession(timeout=timeout, trust_env=False) as session:
                async with session.post("https://api.openai.com/v1/responses", json=payload, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "text/event-stream"}) as response:
                    if response.status >= 400:
                        body = await response.text()
                        raise ProviderUnavailable(f"ChatGPT plan request failed (HTTP {response.status}): {body[:500]}")
                    async for raw in response.content:
                        line = raw.decode("utf-8", errors="replace").strip()
                        if not line.startswith("data: "):
                            continue
                        data = line[6:]
                        if data == "[DONE]":
                            break
                        try:
                            event = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        kind = event.get("type")
                        if kind == "response.output_text.delta":
                            output_text.append(str(event.get("delta", "")))
                        elif kind == "response.output_item.added":
                            item = event.get("item", {})
                            if item.get("type") == "function_call":
                                current = {"id": item.get("call_id", ""), "type": "function", "function": {"name": item.get("name", ""), "arguments": ""}}
                                calls.append(current)
                        elif kind == "response.function_call_arguments.delta" and current is not None:
                            current["function"]["arguments"] += str(event.get("delta", ""))
                        elif kind == "response.output_item.done":
                            item = event.get("item", {})
                            if item.get("type") == "function_call" and calls:
                                calls[-1]["function"]["arguments"] = item.get("arguments", calls[-1]["function"]["arguments"])
                                current = None
                        elif kind == "response.failed":
                            raise ProviderUnavailable("ChatGPT plan request failed.")
        except ProviderUnavailable:
            raise
        except (aiohttp.ClientError, TimeoutError) as exc:
            raise ProviderUnavailable(f"ChatGPT plan connection failed: {exc.__class__.__name__}") from None
        message: dict[str, Any] = {"role": "assistant", "content": "".join(output_text)}
        if calls:
            message["tool_calls"] = calls
        if not output_text and not calls:
            raise ProviderUnavailable("ChatGPT returned no response content.")
        return message
