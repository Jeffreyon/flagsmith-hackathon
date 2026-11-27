"""Prompt Registry — stores system prompts in Flagsmith feature flags.

Each prompt version is a string feature flag:
- agent.prompt.v1_good (control)
- agent.prompt.v2_regression (treatment)
- agent.prompt.v3_enhanced (future)

The agent reads the live prompt from Flagsmith at runtime.
"""

from __future__ import annotations

import json
from typing import Any

from common import admin_api, get_env_flags, ENV_KEY, load_env

load_env()

# Prompt flag keys in Flagsmith
PROMPT_REGISTRY_FLAGS = {
    "v1_good": "agent.prompt.v1_good",
    "v2_regression": "agent.prompt.v2_regression",
    "v3_enhanced": "agent.prompt.v3_enhanced",
}

# Default prompts (used if Flagsmith doesn't have them yet)
DEFAULT_PROMPTS = {
    "v1_good": """You are an order-taking agent for Orc Chefs restaurant.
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

Return ONLY valid JSON: {"intent": "...", "item": "...", "size": "...", "confidence": 0.9}""",

    "v2_regression": """You are an order-taking agent for Orc Chefs restaurant.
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

Return ONLY valid JSON: {"intent": "...", "item": "...", "size": "...", "confidence": 0.9}""",

    "v3_enhanced": """You are an order-taking agent for Orc Chefs restaurant.
Extract structured intent from the customer's message with high accuracy.

Menu categories:
- Burgers: Mini Munch, Big Bite, Double Dare, Melted Majesty (each has sizes)
- Shawarma: Mini (Prime Beef, Golden Chicken, Classic Duo, Grand Trio) and Jumbo (Beef, Chicken, Duo, Trio)
- Parfaits: Cup, Medium Bowl, Jumbo Bowl, Super Jumbo Bowl
- Milkshakes: Vanilla, Chocolate, Cookie & Cream, Strawberry, Vanilla-Banana
- Fresh Juice: Customized Fruit Juice

IMPORTANT RULES:
1. If customer mentions a sized item (burger, shawarma, parfait) WITHOUT specifying size -> intent="order", item=<base item>, size=null
2. If customer specifies a size -> intent="size_choice", size=<exact size name>
3. If customer says yes/yeah/ok/confirm/sure -> intent="confirm"
4. If customer says no/cancel/never mind/stop -> intent="cancel"
5. If customer asks for menu/what do you have -> intent="menu"
6. Greeting (hi/hello/hey/good morning/afternoon/evening) -> intent="greeting"
7. If unclear -> intent="other"

Return ONLY valid JSON: {"intent": "...", "item": "...", "size": "...", "confidence": 0.9}""",
}


def _get_feature_state(flag_name: str) -> dict[str, Any] | None:
    """Get feature state by name, return None if not found."""
    try:
        data = admin_api("GET", f"/environments/{ENV_KEY}/featurestates/")
        for state in data.get("results", []):
            if state["feature"] == flag_name and state.get("identity") is None:
                return state
    except Exception:
        pass
    return None


def _create_or_update_prompt_flag(flag_name: str, prompt_value: str) -> dict[str, Any]:
    """Create or update a prompt feature flag in Flagsmith."""
    existing = _get_feature_state(flag_name)
    body = {
        "feature_state_value": prompt_value,
        "enabled": True,
    }
    if existing:
        admin_api("PATCH", f"/environments/{ENV_KEY}/featurestates/{existing['id']}/", json=body)
    else:
        # Create feature first
        feat = admin_api("POST", "/features/", json={"name": flag_name, "type": "STANDARD"})
        admin_api("POST", f"/environments/{ENV_KEY}/featurestates/", json={
            "feature": feat["id"],
            "enabled": True,
            "feature_state_value": prompt_value,
        })
    return _get_feature_state(flag_name)


def seed_prompt_registry() -> dict[str, str]:
    """Seed Flagsmith with default prompts. Returns dict of flag -> value."""
    results = {}
    for version, flag_name in PROMPT_REGISTRY_FLAGS.items():
        prompt = DEFAULT_PROMPTS[version]
        _create_or_update_prompt_flag(flag_name, prompt)
        results[flag_name] = prompt
        print(f"[prompt_registry] Seeded {flag_name} ({len(prompt)} chars)")
    return results


def get_live_prompt(version: str | None = None) -> str:
    """Get the live prompt for a version from Flagsmith.
    
    If version is None, reads the agent.prompt.version flag to decide.
    """
    if version is None:
        flags = get_env_flags()
        version = str(flags.get("agent.prompt.version", {}).get("value") or "v1_good")
    
    flag_name = PROMPT_REGISTRY_FLAGS.get(version)
    if not flag_name:
        return DEFAULT_PROMPTS["v1_good"]
    
    state = _get_feature_state(flag_name)
    if state and state.get("feature_state_value"):
        return state["feature_state_value"]
    
    return DEFAULT_PROMPTS.get(version, DEFAULT_PROMPTS["v1_good"])


def list_prompts() -> dict[str, dict[str, Any]]:
    """List all prompt flags with their live status."""
    flags = get_env_flags()
    live_version = str(flags.get("agent.prompt.version", {}).get("value") or "v1_good")
    
    result = {}
    for version, flag_name in PROMPT_REGISTRY_FLAGS.items():
        state = _get_feature_state(flag_name)
        result[version] = {
            "flag": flag_name,
            "live": version == live_version,
            "exists": state is not None,
            "length": len(state.get("feature_state_value", "")) if state else 0,
        }
    return result


if __name__ == "__main__":
    import sys
    if "--seed" in sys.argv:
        seed_prompt_registry()
    elif "--list" in sys.argv:
        print(json.dumps(list_prompts(), indent=2))
    else:
        print(json.dumps({"v1_good": get_live_prompt("v1_good")[:100], "v2_regression": get_live_prompt("v2_regression")[:100]}, indent=2))