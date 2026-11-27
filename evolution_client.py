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

    async def send_image(
        self, to: str, image_url: str, caption: str = "", mimetype: str = "image/jpeg"
    ) -> dict[str, Any]:
        """Send an image message via URL (WhatsApp downloads and sends it)."""
        payload = {
            "number": to,
            "mediatype": "image",
            "mimetype": mimetype,
            "media": image_url,
            "caption": caption,
            "fileName": "food.jpg",
        }
        resp = await self._client.post(
            f"/message/sendMedia/{self.config.instance_name}", json=payload
        )
        resp.raise_for_status()
        return resp.json()

    async def mark_read(self, message_id: str, remote_jid: str) -> dict[str, Any]:
        """Mark a message as read (Evolution v2 requires the full message ref)."""
        payload = {
            "readMessages": [
                {"remoteJid": remote_jid, "fromMe": False, "id": message_id}
            ]
        }
        resp = await self._client.put(
            f"/chat/markMessageAsRead/{self.config.instance_name}", json=payload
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
    """Extract a normalized message from an Evolution webhook payload.

    Handles both payload shapes seen in the wild:
      v2: {"data": {"key": {...}, "message": {...}, "messageType": "conversation"}}
      v1: {"data": {"message": {"key": {...}, "message": {...}}}}

    Returns dict with: from_number, message_id, text, timestamp
    Returns None for non-message events (ack, presence, qrcode, etc.)
    """
    if "messages" not in str(payload.get("event", "")).lower().replace("_", "."):
        return None

    data = payload.get("data")
    if isinstance(data, list):
        # Some Evolution events batch their payload; keep the first message-like item
        data = next(
            (
                item
                for item in data
                if isinstance(item, dict) and (item.get("key") or item.get("message"))
            ),
            None,
        )
    if not isinstance(data, dict):
        return None

    message = data.get("message") or {}
    # v1 nests the message one level deeper
    if isinstance(message, dict) and "key" in message:
        data = message
        message = data.get("message") or {}

    key = data.get("key") or message.get("key") or {}
    if key.get("fromMe"):
        return None

    remote_jid = str(key.get("remoteJid") or "")
    if not remote_jid or remote_jid.endswith("@g.us"):
        return None  # ignore groups and malformed entries

    text = ""
    if isinstance(message, dict):
        text = (
            message.get("conversation")
            or (message.get("extendedTextMessage") or {}).get("text")
            or (message.get("buttonsResponseMessage") or {}).get("selectedDisplayText")
            or (message.get("listResponseMessage") or {}).get("title")
            or ""
        )
    if not text:
        return None

    return {
        "from_number": remote_jid.split("@", 1)[0],
        "message_id": key.get("id"),
        "text": text,
        "timestamp": data.get("messageTimestamp"),
    }