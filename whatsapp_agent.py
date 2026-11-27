"""WhatsApp bridge: Evolution API webhook -> AGENT GUARD agent -> Evolution API reply.

Run with: python whatsapp_agent.py
Deploys to Railway as a web service receiving Evolution API webhooks.
"""

from __future__ import annotations

import base64
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import PlainTextResponse

from agent import Agent
from common import load_env, money
from evolution_client import EvolutionClient, EvolutionConfig, parse_webhook
from llm_agent import LLMAgent
from openrouter_client import OpenRouterClient, OpenRouterConfig

load_env()

# Global clients (initialized on startup)
evolution: EvolutionClient | None = None
openrouter: OpenRouterClient | None = None
agent_sessions: dict[str, Agent] = {}  # phone_number -> Agent
agent_class = Agent  # default to rule-based; switch to LLMAgent if OpenRouter configured


@asynccontextmanager
async def lifespan(app: FastAPI):
    global evolution, openrouter

    evo_config = EvolutionConfig.from_env()
    or_config = OpenRouterConfig.from_env()

    if not evo_config.api_key or not evo_config.base_url:
        print("[whatsapp] WARNING: Evolution API not configured")
    else:
        evolution = EvolutionClient(evo_config)
        print(f"[whatsapp] Evolution client ready: {evo_config.base_url}")

    if not or_config.api_key:
        print("[whatsapp] WARNING: OpenRouter not configured")
        agent_class = Agent
        # Fall back to rule-based agent
        # agent_sessions will use Agent (base class) instances
    else:
        openrouter = OpenRouterClient(or_config)
        print(f"[whatsapp] OpenRouter client ready: {or_config.model}")
        agent_class = LLMAgent

    yield

    if evolution:
        await evolution.close()
    if openrouter:
        await openrouter.close()


app = FastAPI(title="AGENT GUARD WhatsApp Bridge", lifespan=lifespan)


def get_agent(phone: str) -> Agent:
    """Get or create agent session for a phone number."""
    if phone not in agent_sessions:
        # Use phone as conversation_id for persistence
        conv_id = f"whatsapp-{phone}"
        agent_sessions[phone] = LLMAgent(conversation_id=conv_id, openrouter=openrouter) if openrouter else Agent(conversation_id=conv_id)
    return agent_sessions[phone]


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "agent-guard-whatsapp"}


async def process_incoming(phone: str, text: str, message_id: str | None) -> str:
    """Run one inbound message through the agent and deliver the reply."""
    print(f"[whatsapp] {phone}: {text[:80]}")

    agent = get_agent(phone)

    # If OpenRouter is configured, use it for the model call
    # (agent.py reads the prompt version from Flagsmith every turn)
    if openrouter:
        agent.model = openrouter.config.model

    try:
        reply = agent.handle(text)
    except Exception as exc:
        print(f"[whatsapp] Agent error: {exc}")
        reply = "Sorry, something went wrong. Please try again."

    if not evolution:
        print(f"[whatsapp] DRY RUN (no Evolution): {phone} <- {reply[:80]}")
        return reply

    # Check if this is an order summary — if so, send food images
    if "Here's your order summary:" in reply:
        cart = agent.cart
        for entry in cart:
            sku = entry["sku"]
            item = agent.by_name.get(sku)
            image_url = item.get("image_url") if item else None
            if not image_url:
                print(f"[whatsapp] No image_url for {sku}")
                continue
            try:
                caption = f"{entry['name']} — {money(entry['price'])}"
                await evolution.send_image(phone, image_url, caption=caption)
                print(f"[whatsapp] Sent image for {entry['name']}")
            except Exception as exc:
                print(f"[whatsapp] Image send error for {entry['name']}: {exc}")

    try:
        await evolution.send_text(phone, reply)
        print(f"[whatsapp] Replied to {phone}")
    except Exception as exc:
        print(f"[whatsapp] Evolution send error: {exc}")

    return reply


@app.post("/webhook/evolution")
async def evolution_webhook(request: Request) -> Response:
    """Receive Evolution API webhook, process with agent, reply via Evolution."""
    payload = await request.json()

    # Save pairing QR codes so the operator can scan qr.png
    event = str(payload.get("event", "")).lower()
    if "qrcode" in event:
        data = payload.get("data") or {}
        qr = data.get("qrcode") or data
        b64 = qr.get("base64") if isinstance(qr, dict) else None
        if b64:
            raw = b64.split(",", 1)[1] if "," in b64 else b64
            try:
                (Path(__file__).resolve().parent / "qr.png").write_bytes(base64.b64decode(raw))
                print("[whatsapp] QR updated -> qr.png")
            except Exception as exc:
                print(f"[whatsapp] QR save error: {exc}")
        return Response(status_code=200)

    msg = parse_webhook(payload)
    if not msg:
        return Response(status_code=200)  # ACK non-message events

    await process_incoming(msg["from_number"], msg["text"], msg.get("message_id"))
    return Response(status_code=200)


@app.post("/webhook/test")
async def test_webhook(body: dict[str, Any]) -> dict[str, Any]:
    """Test endpoint: POST JSON {phone, message} to simulate inbound."""
    phone = str(body.get("phone", "5511999999999"))
    text = body.get("message", "Hi")
    reply = await process_incoming(phone, text, None)
    return {"status": "processed", "phone": phone, "message": text, "reply": reply}


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)