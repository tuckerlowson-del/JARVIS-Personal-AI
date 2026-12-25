"""Optional OpenAI-compatible provider using desktop-only environment secrets."""

from __future__ import annotations

import os
from typing import Any

import aiohttp


class ProviderUnavailable(RuntimeError):
    pass


class OpenAICompatibleProvider:
    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model

    @property
    def configured(self) -> bool:
        return bool(os.environ.get("JARVIS_AI_API_KEY"))

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        key = os.environ.get("JARVIS_AI_API_KEY")
        if not key:
            raise ProviderUnavailable("No AI key is configured. Set JARVIS_AI_API_KEY in the desktop service environment.")
        timeout = aiohttp.ClientTimeout(total=45, connect=8)
        payload: dict[str, Any] = {"model": self.model, "messages": messages, "temperature": 0.2}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        try:
            async with aiohttp.ClientSession(timeout=timeout, trust_env=False) as session:
                async with session.post(
                    self.base_url + "/chat/completions",
                    json=payload,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                ) as response:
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
