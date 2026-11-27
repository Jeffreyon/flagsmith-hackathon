"""Evolution API client for WhatsApp integration.

Evolution API docs: https://doc.evolution-api.com/
Deploy on Railway: https://github.com/EvolutionAPI/evolution-api
"""

from __future__ import annotations

import os
import httpx
from typing import Any
from dataclasses import dataclass


@dataclass
class EvolutionConfig:
    base_url: str
    api_key: str
    instance_name: str

    @classmethod
    def from_env(cls) -> "EvolutionConfig":
        return cls(
            base_url=os.getenv("EVOLUTION_API_URL", "").rstrip("/"),
            api_key=os.getenv("EVOLUTION_API_KEY", ""),
            instance_name=os.getenv("EVOLUTION_INSTANCE_NAME", "agent-guard"),
        )


class EvolutionClient:
    """Minimal Evolution API client for sending/receiving WhatsApp messages."""

    def __init__(self, config: EvolutionConfig | None = None):
        self.config = config or EvolutionConfig.from_env()
        self._client = httpx.AsyncClient(
            base_url=self.config.base_url,
            headers={
                "apikey": self.config.api_key,
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )

    async def send_text(self, to: str, text: str) -> dict[str, Any]:
        """Send a text message to a WhatsApp number."""
        payload = {"number": to, "text": text}
        resp = await self._client.post(
            f"/message/sendText/{self.config.instance_name}", json=payload
        )
        resp.raise_for_status()
        return resp.json()

    async def send_buttons(
        self, to: str, text: str, buttons: list[dict[str, str]], footer: str = ""
    ) -> dict[str, Any]:
        """Send interactive button message."""
        payload = {
            "number": to,
            "text": text,
            "buttons": buttons,
            "footer": footer,
        }
        resp = await self._client.post(
            f"/message/sendButtons/{self.config.instance_name}", json=payload
        )
        resp.raise_for_status()
        return resp.json()

    async def mark_read(self, message_id: str) -> dict[str, Any]:
        """Mark message as read."""
        resp = await self._client.put(
            f"/chat/markMessageAsRead/{self.config.instance_name}",
            json={"messageId": message_id, "status": "read"},
        )
        resp.raise_for_status()
        return resp.json()

    async def get_instance_status(self) -> dict[str, Any]:
        """Check instance connection status."""
        resp = await self._client.get(f"/instance/connectionState/{self.config.instance_name}")
        resp.raise_for_status()
        return resp.json()

    async def create_instance(self, qr_code: bool = True) -> dict[str, Any]:
        """Create WhatsApp instance."""
        payload = {
            "instanceName": self.config.instance_name,
            "qrcode": qr_code,
            "integration": "WHATSAPP-BAILEYS",
        }
        resp = await self._client.post("/instance/create", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "EvolutionClient":
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()


def parse_webhook(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Extract normalized message from Evolution webhook payload.

    Returns dict with: from_number, message_id, text, timestamp
    Returns None for non-message events (ack, presence, etc.)
    """
    data = payload.get("data", {})
    message = data.get("message", {})
    key = message.get("key", {})

    # Skip non-user messages (status, protocol, etc.)
    if key.get("fromMe") or message.get("messageType") != "conversation":
        return None

    return {
        "from_number": key.get("remoteJid", "").replace("@s.whatsapp.net", ""),
        "message_id": key.get("id"),
        "text": message.get("message", {}).get("conversation", ""),
        "timestamp": data.get("messageTimestamp"),
    }