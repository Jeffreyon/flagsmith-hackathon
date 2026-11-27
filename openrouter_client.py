"""OpenRouter client for LLM calls.

OpenRouter API: https://openrouter.ai/docs
"""

from __future__ import annotations

import os
import httpx
from typing import Any
from dataclasses import dataclass


@dataclass
class OpenRouterConfig:
    api_key: str
    base_url: str = "https://openrouter.ai/api/v1"
    # openrouter/auto routes to best free model; or use specific free model like:
    # "meta-llama/llama-3.2-3b-instruct:free"
    # "google/gemma-2-9b-it:free" 
    # "microsoft/phi-3-mini-128k-instruct:free"
    model: str = "openrouter/auto"
    site_url: str = "https://flagsmith-hackathon.local"
    site_name: str = "AGENT GUARD"

    @classmethod
    def from_env(cls) -> "OpenRouterConfig":
        return cls(
            api_key=os.getenv("OPENROUTER_API_KEY", ""),
            model=os.getenv("OPENROUTER_MODEL", "openrouter/auto"),
        )


class OpenRouterClient:
    """Minimal OpenRouter client for chat completions."""

    def __init__(self, config: OpenRouterConfig | None = None):
        self.config = config or OpenRouterConfig.from_env()
        self._client = httpx.AsyncClient(
            base_url=self.config.base_url,
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": self.config.site_url,
                "X-Title": self.config.site_name,
            },
            timeout=60.0,
        )

    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 1000,
    ) -> str:
        """Send chat completion request, return assistant message content."""
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        resp = await self._client.post("/chat/completions", json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]

    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "OpenRouterClient":
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()