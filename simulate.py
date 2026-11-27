"""Scripted customers for volume.

The rules allow scripted conversations; this is how we get enough exposures for
the supervisor without pretending to have real traffic.  Each scripted customer
has a size in mind.  If the agent asks, they answer.  If the agent guesses, they
accept only when the guess matches; otherwise they leave.
"""

from __future__ import annotations

import argparse
import random
import sys
import time

from agent import Agent

SCENARIOS = [
    {
        "request": "Hi! I'd like a burger.",
        "desired": "Mini Munch Burger",
    },
    {
        "request": "Can I get a burger please?",
        "desired": "Double Dare Burger",
    },
    {
        "request": "I'm craving a burger.",
        "desired": "Melted Majesty burger",
    },
    {
        "request": "One burger for me.",
        "desired": "Big Bite Burger",
    },
    {
        "request": "I want a parfait.",
        "desired": "Jumbo Fruit Parfait Bowl",
    },
    {
        "request": "Can I order a parfait?",
        "desired": "Cup Sized Fruit Parfait",
    },
    {
        "request": "I'd love a parfait.",
        "desired": "Super Jumbo Parfait Bowl",
    },
    {
        "request": "Parfait, please.",
        "desired": "Medium Bowl Fruit Parfait",
    },
]


def looks_like_size_question(reply: str) -> bool:
    text = reply.lower()
    return "which" in text and any(
        word in text for word in ("burger", "parfait", "jumbo", "mini", "size")
    )


def run_conversation(agent: Agent, accept_rate: float) -> str:
    scenario = random.choice(SCENARIOS)
    desired = scenario["desired"]

    reply = agent.handle(scenario["request"])
    for _ in range(6):
        if "order summary" in reply.lower():
            if desired.lower() in reply.lower():
                if random.random() <= accept_rate:
                    agent.handle("Yes, that's correct.")
                    return "cart_sent"
                agent.handle("Actually, let me think about it. Never mind.")
                return "abandoned"
            agent.handle(
                f"That's the wrong size — I wanted the {desired}. Never mind."
            )
            return "wrong_size"
        if looks_like_size_question(reply):
            reply = agent.handle(desired)
            continue
        reply = agent.handle("Yes please, that's what I want.")
    return "stuck"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run scripted customer conversations")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--delay", type=float, default=0.05)
    parser.add_argument("--accept-rate", type=float, default=0.85)
    parser.add_argument("--label", default="")
    args = parser.parse_args()

    random.seed(args.seed)
    outcomes = {"cart_sent": 0, "abandoned": 0, "wrong_size": 0, "stuck": 0}
    version = "?"

    for index in range(1, args.count + 1):
        agent = Agent(f"sim-{int(time.time())}-{index}")
        version = agent.version
        outcome = run_conversation(agent, args.accept_rate)
        outcomes[outcome] += 1
        if index % 10 == 0 or index == args.count:
            print(
                f"[{args.label or version}] {index}/{args.count} "
                f"cart_sent={outcomes['cart_sent']} wrong_size={outcomes['wrong_size']} "
                f"abandoned={outcomes['abandoned']} stuck={outcomes['stuck']}",
                flush=True,
            )
        if args.delay:
            time.sleep(args.delay)

    total = sum(outcomes.values())
    print(
        f"\n{args.label or version}: cart_sent {outcomes['cart_sent']}/{total} "
        f"({outcomes['cart_sent'] / total * 100:.0f}%)"
    )


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()
