"""The customer-support agent for Orc Chefs.

The only thing that decides *how* it answers is the Flagsmith flag
`agent.prompt.version`.  The base flag value is read on every turn, so a flip
in the dashboard changes the next reply without a deploy.

Two behaviours:
  v1_good        asks which size before producing an order summary
  v2_regression  skips the size question and guesses a default SKU

The agent appends a line to events.jsonl for every turn, cart_sent, and
handoff, and mirrors the variant + conversion into Flagsmith identity traits so
the experiment results endpoint can compare the two cohorts.
"""

from __future__ import annotations

import argparse
import sys
import uuid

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

VARIANT_TRAIT = f"exp_{PROMPT_FLAG}_variant"
CONVERTED_TRAIT = f"exp_{PROMPT_FLAG}_converted"

HANDOFF_REPLY = (
    "I'm handing this conversation to a person on our team. "
    "They'll pick it up from here."
)

SIZE_GROUPS = {
    "burger": {
        "keywords": ("burger",),
        "sizes": (
            ("mini", "Mini Munch Burger"),
            ("big", "Big Bite Burger"),
            ("double", "Double Dare Burger"),
            ("melted", "Melted Majesty burger"),
        ),
        "default": "Big Bite Burger",
        "question": (
            "Which burger would you like — Mini Munch (NGN 5,000), "
            "Big Bite (NGN 6,500), Double Dare (NGN 8,000), or "
            "Melted Majesty (NGN 9,500)?"
        ),
    },
    "parfait": {
        "keywords": ("parfait",),
        "sizes": (
            ("cup", "Cup Sized Fruit Parfait"),
            ("medium", "Medium Bowl Fruit Parfait"),
            ("jumbo", "Jumbo Fruit Parfait Bowl"),
            ("super jumbo", "Super Jumbo Parfait Bowl"),
        ),
        "default": "Medium Bowl Fruit Parfait",
        "question": (
            "Which parfait — Cup (NGN 6,000), Medium Bowl (NGN 8,000), "
            "Jumbo Bowl (NGN 9,000), or Super Jumbo (NGN 11,000)?"
        ),
    },
    "shawarma": {
        "keywords": ("shawarma", "sharwama"),
        "sizes": (
            ("mini beef", "Mini Prime Beef sharwama"),
            ("mini chicken", "Mini Golden chicken Shawarma"),
            ("mini duo", "Mini Classic Duo sharwama"),
            ("mini trio", "Mini Grand Trio Sharwama"),
            ("jumbo beef", "Jumbo Beef Sharwama"),
            ("jumbo chicken", "Jumbo Golden Chicken Shawarma"),
            ("jumbo duo", "Jumbo Classic Duo"),
            ("jumbo trio", "Jumbo Grand Trio"),
        ),
        "default": "Jumbo Beef Sharwama",
        "question": (
            "Mini or Jumbo — and beef, chicken, classic duo, or grand trio?"
        ),
    },
}

AFFIRMATIVE = (
    "yes",
    "yeah",
    "yep",
    "yup",
    "correct",
    "looks good",
    "send it",
    "confirm",
    "sure",
    "ok",
    "okay",
)

NEGATIVE = (
    "no",
    "nope",
    "wrong",
    "cancel",
    "never mind",
    "forget it",
    "not right",
)


def _normalise(text: str) -> str:
    return " ".join(text.lower().strip().split())


def _is_affirmative(text: str) -> bool:
    message = _normalise(text)
    return any(word in message for word in AFFIRMATIVE)


def _is_negative(text: str) -> bool:
    message = _normalise(text)
    return any(word in message for word in NEGATIVE)


class Agent:
    def __init__(self, conversation_id: str | None = None) -> None:
        self.conversation_id = conversation_id or str(uuid.uuid4())
        self.menu = load_menu()
        self.by_name = {item["name"]: item for item in self.menu}
        self.state = "idle"
        self.cart: list[dict] = []
        self.pending_group: str | None = None
        self.version = CONTROL_VERSION
        self.live = True
        self.model = "gpt-4o-mini"
        self.turns = 0
        self._traits_sent = False
        try:
            self.refresh_flags()
        except Exception as exc:  # pragma: no cover - offline guard
            print(f"[agent] warning: could not read Flagsmith flags: {exc}", file=sys.stderr)

    # ------------------------------------------------------------------ flags
    def refresh_flags(self) -> None:
        flags = get_env_flags()
        self.live = bool(flags.get("agent.live", {}).get("enabled", True))
        self.version = str(flags.get(PROMPT_FLAG, {}).get("value") or CONTROL_VERSION)
        self.model = str(flags.get("agent.model", {}).get("value") or "gpt-4o-mini")

    # ------------------------------------------------------------------ events
    def _log(self, event: str, **extra) -> None:
        append_event(self.conversation_id, self.version, event, **extra)

    def _handoff(self, reason: str) -> str:
        self.state = "handoff"
        self._log("handoff", reason=reason)
        return HANDOFF_REPLY

    # ------------------------------------------------------------------ menu
    def _size_group_for(self, text: str) -> str | None:
        message = _normalise(text)
        for group, spec in SIZE_GROUPS.items():
            if any(keyword in message for keyword in spec["keywords"]):
                return group
        return None

    def _sku_for(self, text: str) -> str | None:
        message = _normalise(text)
        for item in self.menu:
            if item["name"].lower() in message:
                return item["name"]
        return None

    def _resolve_size(self, group: str, text: str) -> str | None:
        message = _normalise(text)
        sizes = sorted(
            SIZE_GROUPS[group]["sizes"], key=lambda pair: len(pair[0]), reverse=True
        )
        for label, sku in sizes:
            if label in message or sku.lower() in message:
                return sku
        return None

    def _size_question(self, group: str) -> str:
        return SIZE_GROUPS[group]["question"]

    def _add(self, sku: str) -> dict:
        item = self.by_name[sku]
        if not item.get("available", True) or item.get("sold_out"):
            raise ValueError(f"{sku} is sold out")
        self.cart.append({"sku": sku, "name": item["name"], "price": item["price"]})
        return item

    def _summary(self) -> str:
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

    def _menu_help(self) -> str:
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

    # ------------------------------------------------------------------ route
    def _route(self, message: str) -> str:
        text = _normalise(message)

        if self.state == "handoff":
            return "A teammate has this conversation now."

        if self.state == "done":
            return "Your order is already with the kitchen. Anything else?"

        if self.state == "awaiting_size":
            assert self.pending_group is not None
            sku = self._resolve_size(self.pending_group, message)
            if sku is None:
                return self._size_question(self.pending_group)
            self._add(sku)
            self.state = "summary_sent"
            self.pending_group = None
            return self._summary()

        if self.state == "summary_sent":
            if _is_affirmative(message):
                self.state = "done"
                total = sum(entry["price"] for entry in self.cart)
                self._log(
                    "cart_sent",
                    total=total,
                    items=[entry["sku"] for entry in self.cart],
                )
                set_traits(self.conversation_id, {CONVERTED_TRAIT: True})
                return "Order sent to the kitchen. We'll start on it now."
            if _is_negative(message):
                return self._handoff("customer rejected the order summary")
            return "Just to confirm — shall I send this order? Reply YES or NO."

        # idle
        if "menu" in text or "what do you have" in text:
            return self._menu_help()

        # First, try to match a specific menu item
        sku = self._sku_for(message)
        if sku:
            self._add(sku)
            self.state = "summary_sent"
            return self._summary()

        # If no exact item match, check if user mentioned a food item
        # This handles cases like "I would like a parfait" where the full
        # item name isn't in the message but a food keyword is
        food_keywords = ["burger", "parfait", "shawarma", "milkshake", "juice"]
        matched_group = None
        matched_item = None
        for word in text.split():
            word_lower = word.lower()
            if word_lower in food_keywords:
                # Find the corresponding SIZE_GROUP key
                for group, spec in SIZE_GROUPS.items():
                    if word_lower in spec["keywords"]:
                        matched_group = group
                        # Find matching item from menu
                        for item in self.menu:
                            if word_lower in item["name"].lower():
                                matched_item = item
                                break
                        break
                if matched_group and matched_item:
                    break

        if matched_group and matched_item:
            self._add(matched_item["name"])
            # In v1, ask which size; in v2, guess default size
            if self.version == TREATMENT_VERSION:
                default_sku = SIZE_GROUPS[matched_group]["default"]
                self._add(default_sku)
                self.state = "summary_sent"
                return self._summary()
            self.pending_group = matched_group
            self.state = "awaiting_size"
            return self._size_question(matched_group)

        # If no food item matched, check size groups
        group = self._size_group_for(message)
        if group:
            if self.version == TREATMENT_VERSION:
                # The regression: skip the size question and guess.
                default_sku = SIZE_GROUPS[group]["default"]
                self._add(default_sku)
                self.state = "summary_sent"
                return self._summary()
            self.pending_group = group
            self.state = "awaiting_size"
            return self._size_question(group)

        if any(word in text for word in ("hi", "hello", "hey", "good morning")):
            return (
                "Hi, welcome to Orc Chefs. I can take your order from our menu. "
                "What are you in the mood for?"
            )

        if any(word in text for word in ("order", "buy", "want", "get me")):
            return (
                "I can help with that. Tell me the item you'd like — for example "
                "a burger, shawarma, parfait, milkshake, or fresh juice."
            )

        return (
            "I can take an order from the Orc Chefs menu. "
            "What would you like?"
        )

    # ------------------------------------------------------------------ public
    def handle(self, message: str) -> str:
        self.refresh_flags()
        self._log("turn", role="customer", text=message)
        if not self.live:
            return self._handoff("agent.live is off")

        if not self._traits_sent:
            try:
                set_traits(self.conversation_id, {VARIANT_TRAIT: self.version})
                self._traits_sent = True
            except Exception as exc:  # pragma: no cover - network guard
                print(f"[agent] warning: could not set variant trait: {exc}", file=sys.stderr)

        self.turns += 1
        try:
            reply = self._route(message)
        except ValueError as exc:
            reply = f"Sorry — {exc}. Want to try something else?"
        self._log("turn", role="agent", text=reply)
        return reply


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Orc Chefs customer-support agent")
    parser.add_argument("--conv-id", help="conversation id (default: random)")
    parser.add_argument("--message", help="send one message and exit")
    args = parser.parse_args()

    agent = Agent(args.conv_id)
    agent.refresh_flags()

    if args.message:
        reply = agent.handle(args.message)
        print(f"agent [{agent.version}]> {reply}")
        return

    print(f"Orc Chefs agent — prompt {agent.version} (Ctrl+C to quit)")
    print("Type a customer message and press Enter.\n")
    while True:
        try:
            message = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not message:
            continue
        reply = agent.handle(message)
        print(f"agent [{agent.version}]> {reply}\n")


if __name__ == "__main__":
    main()
