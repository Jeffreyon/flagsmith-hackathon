"""WhatsApp bridge: Evolution API webhook -> AGENT GUARD agent -> Evolution API reply.

Run with: python whatsapp_agent.py
Deploys to Railway as a web service receiving Evolution API webhooks.
"""

from __future__ import annotations

import os
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import PlainTextResponse

from agent import Agent
from common import load_env
from evolution_client import EvolutionClient, EvolutionConfig, parse_webhook
from openrouter_client import OpenRouterClient, OpenRouterConfig

load_env()

# Global clients (initialized on startup)
evolution: EvolutionClient | None = None
openrouter: OpenRouterClient | None = None
agent_sessions: dict[str, Agent] = {}  # phone_number -> Agent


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
    else:
        openrouter = OpenRouterClient(or_config)
        print(f"[whatsapp] OpenRouter client ready: {or_config.model}")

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
        agent_sessions[phone] = Agent(conversation_id=conv_id)
    return agent_sessions[phone]


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "agent-guard-whatsapp"}


@app.post("/webhook/evolution")
async def evolution_webhook(request: Request) -> Response:
    """Receive Evolution API webhook, process with agent, reply via Evolution."""
    payload = await request.json()

    # Parse webhook
    msg = parse_webhook(payload)
    if not msg:
        return Response(status_code=200)  # ACK non-message events

    phone = msg["from_number"]
    text = msg["text"]
    message_id = msg["message_id"]

    print(f"[whatsapp] {phone}: {text[:80]}")

    # Get agent for this conversation
    agent = get_agent(phone)

    # If OpenRouter is configured, use it for the model call
    # (agent.py uses common.get_env_flags which reads from Flagsmith)
    # We'll inject the model via Flagsmith flag or env var
    if openrouter:
        # Override the agent's model call to use OpenRouter
        original_model = agent.model
        agent.model = openrouter.config.model

    # Process message through agent
    try:
        reply = agent.handle(text)
    except Exception as exc:
        print(f"[whatsapp] Agent error: {exc}")
        reply = "Sorry, something went wrong. Please try again."

    # Send reply via Evolution API
    if evolution:
        try:
            await evolution.send_text(phone, reply)
            await evolution.mark_read(message_id)
            print(f"[whatsapp] Replied to {phone}")
        except Exception as exc:
            print(f"[whatsapp] Evolution send error: {exc}")
    else:
        print(f"[whatsapp] DRY RUN (no Evolution): {phone} <- {reply[:80]}")

    return Response(status_code=200)


@app.post("/webhook/test")
async def test_webhook(request: Request) -> dict[str, Any]:
    """Test endpoint: POST JSON {phone, message} to simulate inbound."""
    body = await request.json()
    phone = body.get("phone", "5511999999999")
    text = body.get("message", "Hi")

    # Simulate webhook payload
    fake_payload = {
        "event": "messages.upsert",
        "data": {
            "messageTimestamp": int(__import__("time").time()),
            "message": {
                "key": {
                    "remoteJid": f"{phone}@s.whatsapp.net",
                    "fromMe": False,
                    "id": str(uuid.uuid4()),
                },
                "messageType": "conversation",
                "message": {"conversation": text},
            },
        },
    }
    await evolution_webhook(Request(scope={"type": "http"}, receive=lambda: fake_payload))
    return {"status": "processed", "phone": phone, "message": text}


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)