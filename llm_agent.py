"""LLM-enhanced agent using OpenRouter for NLU and response generation.

This agent uses an LLM (via OpenRouter) as the primary driver for intent
understanding and response generation. The system prompt read from Flagsmith
controls the key behavioral difference: whether the agent asks which size the
customer wants before producing an order summary (v1_good) or guesses a default
size and skips the question entirely (v2_regression).

The rule-based Agent is kept as a fallback when OpenRouter is not configured.

Prompts are stored in Flagsmith via prompt_registry.py and read at runtime,
so a flip of agent.prompt.version swaps system prompts without redeploy.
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
from evolution_client import EvolutionClient, EvolutionConfig, parse_webhook

from openrouter_client import OpenRouterClient, OpenRouterConfig
from prompt_registry import get_live_prompt


@dataclass
class ParsedIntent:
    intent: str  # "order", "menu", "size_choice", "confirm", "cancel", "greeting", "other"
    item: str | None = None
    size: str | None = None
    confidence: float = 0.0


class LLMAgent(Agent):
    """Agent that uses OpenRouter for NLU and response generation.

    System prompt read from Flagsmith via get_live_prompt() controls the
    behavioral difference:
      - v1_good: MUST ask which size before producing order summary
      - v2_regression: guess default size, skip the size question

    Conversation history (last N turns) is maintained for context.
    """

    def __init__(
        self,
        conversation_id: str | None = None,
        openrouter: OpenRouterClient | None = None,
    ):
        super().__init__(conversation_id)
        self.openrouter = openrouter
        self.history: list[dict[str, str]] = []  # {"role": "user"/"assistant", "content": "..."}
        self._max_history = 12  # keep last 6 user + 6 assistant turns
        self._llm_cache: dict[str, str] = {}

    def _add_to_history(self, role: str, content: str) -> None:
        """Add a turn to the conversation history, trimming to max."""
        self.history.append({"role": role, "content": content})
        if len(self.history) > self._max_history:
            self.history = self.history[-self._max_history:]

    def _build_system_prompt(self) -> str:
        """Return the system prompt for the current flag version."""
        # The prompt already contains menu, categories, and all rules
        return get_live_prompt()

    async def _call_llm(self, user_message: str) -> str | None:
        """Call OpenRouter LLM with system prompt + history + user message.

        Returns the raw text response, or None on failure.
        """
        if not self.openrouter:
            return None

        cache_key = f"{self.version}:{user_message}"
        if cache_key in self._llm_cache:
            return self._llm_cache[cache_key]

        system_prompt = self._build_system_prompt()

        # Build messages: system + history (as alternating user/assistant) + current user
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]

        # Convert history to alternating user/assistant messages
        for turn in self.history:
            if turn["role"] == "user":
                messages.append({"role": "user", "content": turn["content"]})
            else:
                messages.append({"role": "assistant", "content": turn["content"]})

        messages.append({"role": "user", "content": user_message})

        try:
            response = await self.openrouter.chat(
                messages, temperature=0.1, max_tokens=500
            )
            # Cache the response
            self._llm_cache[cache_key] = response
            return response
        except Exception as exc:
            print(
                f"[llm_agent] LLM call failed: {exc}", file=sys.stderr
            )
            return None

    def _parse_llm_response(self, response: str) -> dict[str, Any]:
        """Parse the LLM's JSON response.

        Expected format: {"intent": "...", "item": "...", "size": "...", "action": "..."}
        """
        try:
            # Extract JSON from the response (LLM may add surrounding text)
            start = response.index("{")
            end = response.rindex("}") + 1
            data = json.loads(response[start:end])
            return data
        except (ValueError, KeyError) as exc:
            print(f"[llm_agent] Failed to parse LLM response: {exc}", file=sys.stderr)
            return {}

    def _handle_order(self, parsed: dict[str, Any]) -> str:
        """Handle an order intent from the LLM.

        If size is specified in parsed, add it and produce summary.
        If size is NOT specified and we're in v1 mode, ask for size.
        If size is NOT specified and we're in v2 mode, guess default and produce summary.
        """
        item = parsed.get("item")
        size = parsed.get("size")

        if not item:
            return "I'm not sure what you'd like to order. Could you tell me what you're in the mood for?"

        # Find the item in our menu
        menu = load_menu()
        matched_item = None
        for m in menu:
            if m["name"].lower() == item.lower() or item.lower() in m["name"].lower():
                matched_item = m
                break

        if not matched_item:
            # Item not in menu; try to find a close match
            for m in menu:
                if any(kw in m["name"].lower() for kw in item.lower().split()):
                    matched_item = m
                    break

        if not matched_item:
            return f"I'm not sure we have {item}. Would you like to see our menu?"

        # Add item to cart
        self._add(matched_item["sku"])

        # Determine if we should ask for size
        # Check the current flag version
        flags = get_env_flags()
        version = str(flags.get(PROMPT_FLAG, {}).get("value") or CONTROL_VERSION)

        if version == TREATMENT_VERSION:
            # v2_regression: guess default size and produce summary immediately
            # Find the size group for this item and use default
            default_size = None
            for group, spec in SIZE_GROUPS.items():
                if any(kw in matched_item["name"].lower() for kw in spec["keywords"]):
                    # Check if a default was specified in the LLM parse
                    if parsed.get("size"):
                        default_size = parsed["size"]
                    else:
                        default_size = spec["default"]
                    break

            self._add_default_size(default_size)
            self.state = "summary_sent"
            return self._summary()
        else:
            # v1_good: must ask which size before producing summary
            # Find the size group
            self.pending_group = matched_item["name"]
            self.state = "awaiting_size"
            return self._size_question(matched_item["name"])

    def _handle_confirm(self, parsed: dict[str, Any]) -> str:
        """Handle confirm intent (customer said yes/yeah/ok)."""
        self.state = "done"
        total = sum(e["price"] for e in self.cart)
        self._log("cart_sent", total=total, items=[e["sku"] for e in self.cart])
        set_traits(
            self.conversation_id, {f"exp_{PROMPT_FLAG}_converted": True}
        )
        return "Order sent to the kitchen. We'll start on it now."

    def _handle_cancel(self, parsed: dict[str, Any]) -> str:
        """Handle cancel intent."""
        self.state = "done"
        return "No problem! Let me know if you'd like to order anything else."

    def _handle_menu(self, parsed: dict[str, Any]) -> str:
        """Handle menu request."""
        return self._menu_help()

    def _handle_greeting(self, parsed: dict[str, Any]) -> str:
        """Handle greeting."""
        return (
            "Hi, welcome to Orc Chefs! I can take your order from our menu. "
            "What are you in the mood for?"
        )

    def _handle_other(self, parsed: dict[str, Any]) -> str:
        """Handle unrecognized intent."""
        return (
            "I can take an order from the Orc Chefs menu. "
            "Tell me what you'd like — for example a burger, shawarma, parfait, "
            "milkshake, or fresh juice."
        )

    async def _route_with_intent(self, intent: ParsedIntent, raw_message: str) -> str:
        """Route using parsed intent from the LLM."""

        # Delegate to parent's state machine entry points but with LLM-parsed data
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
                set_traits(
                    self.conversation_id, {f"exp_{PROMPT_FLAG}_converted": True}
                )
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
            # Delegate to the order handler which respects the flag version
            return await self._handle_order_with_intent(intent)

        if intent.intent == "cancel":
            return self._handoff("customer cancelled")

        # Default fallback
        return (
            "I can take an order from the Orc Chefs menu. "
            "Tell me what you'd like — for example a burger, shawarma, parfait, "
            "milkshake, or fresh juice."
        )

    async def _handle_order_with_intent(self, intent: ParsedIntent) -> str:
        """Handle order intent using the flag-version-aware logic."""
        return await self._handle_order(vars(intent))

    async def handle(self, message: str) -> str:
        """Process message with LLM-enhanced parsing and response generation."""

        self.refresh_flags()
        self._add_to_history("user", message)
        self._log("turn", role="customer", text=message)

        if not self.live:
            return self._handoff("agent.live is off")

        if not self._traits_sent:
            try:
                set_traits(self.conversation_id, {f"exp_{PROMPT_FLAG}_variant": self.version})
                self._traits_sent = True
            except Exception as exc:
                print(
                    f"[llm_agent] warning: could not set variant trait: {exc}",
                    file=sys.stderr,
                )

        self.turns += 1

        # Step 1: Try LLM first
        llm_response = await self._call_llm(message)

        if llm_response:
            # Parse the LLM's response
            parsed = self._parse_llm_response(llm_response)
            intent_str = parsed.get("intent", "other")

            # Map to ParsedIntent
            intent = ParsedIntent(
                intent=intent_str,
                item=parsed.get("item"),
                size=parsed.get("size"),
                confidence=parsed.get("confidence", 0.5),
            )

            # Add assistant response to history
            self._add_to_history("assistant", llm_response)

            # Route based on parsed intent
            reply = await self._route_with_intent(intent, message)

            self._log("turn", role="agent", text=reply)
            return reply

        # Step 2: Fall back to rule-based agent
        print("[llm_agent] Falling back to rule-based agent", file=sys.stderr)
        # Use the parent's rule-based handling as fallback
        # We'll call the rule-based _parse_rule_based and route accordingly
        normalized = " ".join(message.lower().strip().split())

        # Check affirmatives/negatives first
        if any(w in normalized for w in AFFIRMATIVE):
            self.state = "done"
            total = sum(e["price"] for e in self.cart)
            self._log("cart_sent", total=total, items=[e["sku"] for e in self.cart])
            set_traits(
                self.conversation_id, {f"exp_{PROMPT_FLAG}_converted": True}
            )
            return "Order sent to the kitchen. We'll start on it now."

        if any(w in normalized for w in NEGATIVE):
            self.state = "done"
            return "No problem! Let me know if you'd like to order anything else."

        # Menu request
        if "menu" in normalized or "what do you have" in normalized:
            return self._menu_help()

        # Greeting
        if any(w in normalized for w in ("hi", "hello", "hey", "good morning")):
            return (
                "Hi, welcome to Orc Chefs. I can take your order from our menu. "
                "What are you in the mood for?"
            )

        # Size group detection
        for group, spec in SIZE_GROUPS.items():
            if any(kw in normalized for kw in spec["keywords"]):
                # Check if specific size mentioned
                for label, sku in spec["sizes"]:
                    if label in normalized or sku.lower() in normalized:
                        self._add(sku)
                        self.state = "summary_sent"
                        self.pending_group = None
                        return self._summary()
                # Base item without size
                return self._add_and_summary(group)

        # Direct SKU match
        for item in self.menu:
            if item["name"].lower() in normalized:
                self._add(item["sku"])
                self.state = "summary_sent"
                return self._summary()

        # Order intent keywords
        if any(w in normalized for w in ("order", "buy", "want", "get me", "i'd like", "i would like")):
            # In v1, this triggers asking for size; in v2, it goes straight to summary
            flags = get_env_flags()
            version = str(flags.get(PROMPT_FLAG, {}).get("value") or CONTROL_VERSION)
            if version == TREATMENT_VERSION:
                # v2_regression: guess default size
                for group, spec in SIZE_GROUPS.items():
                    if any(kw in normalized for kw in spec["keywords"]):
                        self._add_default_size(spec["default"])
                        self.state = "summary_sent"
                        return self._summary()
            else:
                # v1_good: ask for size
                self.pending_group = None
                # Find which group
                for group, spec in SIZE_GROUPS.items():
                    if any(kw in normalized for kw in spec["keywords"]):
                        self.pending_group = group
                        break
                if self.pending_group:
                    self.state = "awaiting_size"
                    return self._size_question(self.pending_group)

        return (
            "I can take an order from the Orc Chefs menu. "
            "Tell me what you'd like — for example a burger, shawarma, parfait, "
            "milkshake, or fresh juice."
        )

    def _add_and_summary(self, group: str) -> str:
        """Add item from group and produce summary (for rule-based fallback)."""
        # Find SKU in group
        for sku in self.by_name:
            if self.by_name[sku]["name"].lower() in group.lower() and not self.by_name[sku].get("sold_out"):
                self._add(sku)
                self.state = "summary_sent"
                return self._summary()
        return self._menu_help()

    def _add_default_size(self, size_label: str | None) -> None:
        """Add item with the given default size label (rule-based fallback)."""
        if not size_label:
            return
        for sku, info in self.by_name.items():
            if info["name"].lower() == size_label.lower() or size_label.lower() in sku.lower():
                self._add(sku)
                return

    def _size_question(self, item_name: str) -> str:
        """Produce the size-asking question (rule-based fallback)."""
        # Get available sizes for the pending item group
        sizes_text = ""
        for group, spec in SIZE_GROUPS.items():
            if any(kw in item_name.lower() for kw in spec["keywords"]):
                size_names = [label for label, _ in spec["sizes"]]
                sizes_text = ", ".join(size_names)
                break

        if sizes_text:
            return f"Which size would you like — {sizes_text}?"
        return "Which size would you like?"

    def _menu_help(self) -> str:
        """Show available categories (rule-based fallback)."""
        categories: dict[str, list[str]] = {}
        for item in self.menu:
            categories.setdefault(item["category"], []).append(item["name"])
        lines = ["Here's what we have:"]
        for category, names in categories.items():
            lines.append(f"- {category}: {', '.join(names[:4])}")
            if len(names) > 4:
                lines.append(f"  (and {len(names) - 4} more)")
        lines.append("Tell me what you'd like and I'll put it together.")
        return "\n".join(lines)

    def _summary(self) -> str:
        """Produce the order summary (rule-based fallback)."""
        lines = ["Here's your order summary:"]
        total = 0
        prep = 0
        for entry in self.cart:
            lines.append(f"1x {entry['name']} — {money(entry['price'])}")
            total += entry["price"]
            prep = max(prep, self.by_name[entry["sku"]].get("prep_time_minutes") or 0)
        lines.append(f"Total: {money(total)}")
        if prep:
            lines.append(f"Ready in about {prep} minutes.")
        lines.append("Reply YES and I'll send it to the kitchen.")
        return "\n".join(lines)


async def run_llm_agent(
    message: str,
    conversation_id: str | None = None,
    openrouter: OpenRouterClient | None = None,
) -> str:
    """Convenience function for single-turn LLM agent."""
    agent = LLMAgent(conversation_id, openrouter)
    return await agent.handle(message)