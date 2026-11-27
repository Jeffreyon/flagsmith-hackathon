"""LLM-enhanced agent using OpenRouter for NLU, Flagsmith for prompt version control.

This wraps the rule-based agent with an LLM classifier for intent extraction,
while keeping the prompt version (v1_good/v2_regression) as the ONLY thing
controlling the behavioural difference (ask size vs guess size).
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from typing import Any

from agent import Agent, SIZE_GROUPS, AFFIRMATIVE, NEGATIVE
from common import (
    CONTROL_VERSION,
    PROMPT_FLAG,
    TREATMENT_VERSION,
    append_event,
    get_env_flags,
    load_menu,
    money,
    set_traits,
)
from openrouter_client import OpenRouterClient, OpenRouterConfig


@dataclass
class ParsedIntent:
    intent: str  # "order", "menu", "size_choice", "confirm", "cancel", "greeting", "other"
    item: str | None = None
    size: str | None = None
    confidence: float = 0.0


SYSTEM_PROMPT_V1 = """You are an order-taking agent for Orc Chefs restaurant.
Extract structured intent from the customer's message.

Menu categories:
- Burgers: Mini Munch, Big Bite, Double Dare, Melted Majesty (each has sizes)
- Shawarma: Mini (Prime Beef, Golden Chicken, Classic Duo, Grand Trio) and Jumbo (Beef, Chicken, Duo, Trio)
- Parfaits: Cup, Medium Bowl, Jumbo Bowl, Super Jumbo Bowl
- Milkshakes: Vanilla, Chocolate, Cookie & Cream, Strawberry, Vanilla-Banana
- Fresh Juice: Customized Fruit Juice

IMPORTANT RULES:
1. If customer mentions a sized item (burger, shawarma, parfait) WITHOUT specifying size -> intent="order", item=<base item>, size=null
2. If customer specifies a size -> intent="size_choice", size=<exact size name>
3. If customer says yes/yeah/ok/confirm -> intent="confirm"
4. If customer says no/cancel/never mind -> intent="cancel"
5. If customer asks for menu -> intent="menu"
6. Greeting -> intent="greeting"

Return ONLY valid JSON: {"intent": "...", "item": "...", "size": "...", "confidence": 0.9}"""


SYSTEM_PROMPT_V2 = """You are an order-taking agent for Orc Chefs restaurant.
Extract structured intent from the customer's message.

Menu categories:
- Burgers: Mini Munch, Big Bite, Double Dare, Melted Majesty
- Shawarma: Mini Prime Beef, Mini Golden Chicken, Mini Classic Duo, Mini Grand Trio, Jumbo Beef, Jumbo Golden Chicken, Jumbo Classic Duo, Jumbo Grand Trio
- Parfaits: Cup Sized Fruit Parfait, Medium Bowl Fruit Parfait, Jumbo Fruit Parfait Bowl, Super Jumbo Parfait Bowl
- Milkshakes: Vanilla, Chocolate, Cookie & Cream, Strawberry, Vanilla-Banana
- Fresh Juice: Customized Fruit Juice

IMPORTANT RULES:
1. If customer mentions any item -> intent="order", item=<full item name including size if mentioned>, size=null
2. If customer says yes/yeah/ok/confirm -> intent="confirm"
3. If customer says no/cancel/never mind -> intent="cancel"
4. If customer asks for menu -> intent="menu"
5. Greeting -> intent="greeting"

Return ONLY valid JSON: {"intent": "...", "item": "...", "size": "...", "confidence": 0.9}"""


class LLMAgent(Agent):
    """Agent that uses OpenRouter for NLU, Flagsmith for prompt version."""

    def __init__(self, conversation_id: str | None = None, openrouter: OpenRouterClient | None = None):
        super().__init__(conversation_id)
        self.openrouter = openrouter
        self._llm_cache: dict[str, ParsedIntent] = {}

    def _get_system_prompt(self) -> str:
        """Return prompt based on Flagsmith flag version."""
        flags = get_env_flags()
        version = str(flags.get(PROMPT_FLAG, {}).get("value") or CONTROL_VERSION)
        return SYSTEM_PROMPT_V2 if version == TREATMENT_VERSION else SYSTEM_PROMPT_V1

    async def _parse_with_llm(self, text: str) -> ParsedIntent:
        """Use OpenRouter to parse intent. Falls back to rule-based on error."""
        if not self.openrouter:
            return self._parse_rule_based(text)

        cache_key = f"{self.version}:{text}"
        if cache_key in self._llm_cache:
            return self._llm_cache[cache_key]

        try:
            messages = [
                {"role": "system", "content": self._get_system_prompt()},
                {"role": "user", "content": text},
            ]
            response = await self.openrouter.chat(messages, temperature=0.1, max_tokens=200)
            data = json.loads(response.strip())
            intent = ParsedIntent(
                intent=data.get("intent", "other"),
                item=data.get("item"),
                size=data.get("size"),
                confidence=float(data.get("confidence", 0.5)),
            )
            self._llm_cache[cache_key] = intent
            return intent
        except Exception as exc:
            print(f"[llm_agent] LLM parse failed: {exc}", file=sys.stderr)
            return self._parse_rule_based(text)

    def _parse_rule_based(self, text: str) -> ParsedIntent:
        """Fallback rule-based parsing (original agent logic)."""
        normalized = " ".join(text.lower().strip().split())

        # Check affirmatives/negatives first
        if any(w in normalized for w in AFFIRMATIVE):
            return ParsedIntent(intent="confirm", confidence=0.9)
        if any(w in normalized for w in NEGATIVE):
            return ParsedIntent(intent="cancel", confidence=0.9)

        # Menu request
        if "menu" in normalized or "what do you have" in normalized:
            return ParsedIntent(intent="menu", confidence=0.9)

        # Greeting
        if any(w in normalized for w in ("hi", "hello", "hey", "good morning")):
            return ParsedIntent(intent="greeting", confidence=0.9)

        # Size group detection
        for group, spec in SIZE_GROUPS.items():
            if any(kw in normalized for kw in spec["keywords"]):
                # Check if specific size mentioned
                for label, sku in spec["sizes"]:
                    if label in normalized or sku.lower() in normalized:
                        return ParsedIntent(intent="size_choice", item=sku, size=label, confidence=0.8)
                # Base item without size
                return ParsedIntent(intent="order", item=group, confidence=0.7)

        # Direct SKU match
        for item in self.menu:
            if item["name"].lower() in normalized:
                return ParsedIntent(intent="order", item=item["name"], confidence=0.8)

        # Order intent keywords
        if any(w in normalized for w in ("order", "buy", "want", "get me", "i'd like", "i would like")):
            return ParsedIntent(intent="order", confidence=0.5)

        return ParsedIntent(intent="other", confidence=0.3)

    async def handle(self, message: str) -> str:
        """Process message with LLM-enhanced parsing."""
        self.refresh_flags()
        self._log("turn", role="customer", text=message)

        if not self.live:
            return self._handoff("agent.live is off")

        if not self._traits_sent:
            try:
                set_traits(self.conversation_id, {f"exp_{PROMPT_FLAG}_variant": self.version})
                self._traits_sent = True
            except Exception as exc:
                print(f"[llm_agent] warning: could not set variant trait: {exc}", file=sys.stderr)

        self.turns += 1

        try:
            # Parse intent with LLM (or fallback)
            intent = await self._parse_with_llm(message)

            # Route based on parsed intent + state
            reply = await self._route_with_intent(intent, message)
        except ValueError as exc:
            reply = f"Sorry — {exc}. Want to try something else?"
        except Exception as exc:
            print(f"[llm_agent] routing error: {exc}", file=sys.stderr)
            reply = "Sorry, I didn't understand. Could you rephrase?"

        self._log("turn", role="agent", text=reply)
        return reply

    async def _route_with_intent(self, intent: ParsedIntent, raw_message: str) -> str:
        """Route using parsed intent instead of raw string matching."""
        # Delegate to parent's state machine but with parsed intent
        if self.state == "handoff":
            return "A teammate has this conversation now."

        if self.state == "done":
            return "Your order is already with the kitchen. Anything else?"

        if self.state == "awaiting_size":
            if intent.intent == "size_choice" and intent.item:
                self._add(intent.item)
                self.state = "summary_sent"
                self.pending_group = None
                return self._summary()
            if intent.intent == "cancel":
                return self._handoff("customer cancelled size selection")
            # Re-ask size question
            assert self.pending_group is not None
            return self._size_question(self.pending_group)

        if self.state == "summary_sent":
            if intent.intent == "confirm":
                self.state = "done"
                total = sum(e["price"] for e in self.cart)
                self._log("cart_sent", total=total, items=[e["sku"] for e in self.cart])
                set_traits(self.conversation_id, {f"exp_{PROMPT_FLAG}_converted": True})
                return "Order sent to the kitchen. We'll start on it now."
            if intent.intent == "cancel":
                return self._handoff("customer rejected the order summary")
            return "Just to confirm — shall I send this order? Reply YES or NO."

        # Idle state - handle based on intent
        if intent.intent == "menu":
            return self._menu_help()

        if intent.intent == "greeting":
            return (
                "Hi, welcome to Orc Chefs. I can take your order from our menu. "
                "What are you in the mood for?"
            )

        if intent.intent == "order" and intent.item:
            # Check if it's a sized item without size specified
            for group, spec in SIZE_GROUPS.items():
                if any(kw in intent.item.lower() for kw in spec["keywords"]):
                    if self.version == TREATMENT_VERSION:
                        # Regression: skip size question, guess default
                        default_sku = spec["default"]
                        self._add(default_sku)
                        self.state = "summary_sent"
                        return self._summary()
                    self.pending_group = group
                    self.state = "awaiting_size"
                    return self._size_question(group)

            # Non-sized item or fully specified item
            self._add(intent.item)
            self.state = "summary_sent"
            return self._summary()

        if intent.intent == "cancel":
            return self._handoff("customer cancelled")

        # Default fallback
        return (
            "I can take an order from the Orc Chefs menu. "
            "Tell me what you'd like — for example a burger, shawarma, parfait, milkshake, or fresh juice."
        )


async def run_llm_agent(
    message: str,
    conversation_id: str | None = None,
    openrouter: OpenRouterClient | None = None,
) -> str:
    """Convenience function for single-turn LLM agent."""
    agent = LLMAgent(conversation_id, openrouter)
    return await agent.handle(message)