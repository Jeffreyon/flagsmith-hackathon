"""Watch the experiment and draft a change. Never apply one.

Every 60 seconds:
  1. read the live value of agent.prompt.version from Flagsmith
  2. pull cart_sent results for both variants from Flagsmith
  3. if the live variant has >= 30 exposures and a win probability under 40%,
     write draft.json and print a plain-English proposal
  4. otherwise print why it is not acting

The draft names the flag, the current value, the target value, the metric with
counts on both sides, and the hypothesis.  It changes nothing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from typing import Any

from common import (
    CONTROL_VERSION,
    DRAFT_PATH,
    LIVE_FLAG,
    MIN_EXPOSURES,
    PROMPT_FLAG,
    WIN_PROBABILITY_THRESHOLD,
    get_experiment_results,
    get_live_version,
)

HYPOTHESIS = (
    "v2_regression skips the size question, so customers receive a summary "
    "with the wrong size and abandon before the cart is sent."
)


def _variant(results: dict[str, Any], name: str) -> dict[str, Any] | None:
    for variant in results.get("variants", []):
        if variant.get("variant") == name:
            return variant
    return None


def _rate(variant: dict[str, Any] | None) -> str:
    if not variant:
        return "no data"
    evaluations = variant.get("evaluations", 0)
    conversions = variant.get("conversions", 0)
    rate = variant.get("conversion_rate", 0)
    return f"{conversions}/{evaluations} ({rate:.0f}%)"


def build_draft() -> tuple[dict[str, Any] | None, str]:
    live_version = get_live_version()
    results = get_experiment_results()
    statistics = results.get("statistics", {})
    chance_to_win = statistics.get("chance_to_win", {})

    live = _variant(results, live_version)
    control = _variant(results, CONTROL_VERSION)

    if live is None:
        return None, f"no experiment data for the live version ({live_version})"

    exposures = live.get("evaluations", 0)
    if exposures < MIN_EXPOSURES:
        return (
            None,
            f"live version {live_version} has {exposures} exposures "
            f"(minimum {MIN_EXPOSURES})",
        )

    win_probability = chance_to_win.get(live_version)
    if win_probability is None:
        return None, "Flagsmith has not produced a win probability yet"
    if win_probability >= WIN_PROBABILITY_THRESHOLD:
        return (
            None,
            f"live version {live_version} win probability is "
            f"{win_probability:.1%} (threshold {WIN_PROBABILITY_THRESHOLD:.0%})",
        )

    if live_version != CONTROL_VERSION and control is not None:
        action = "rollback"
        flag = PROMPT_FLAG
        current = live_version
        target = CONTROL_VERSION
        hypothesis = HYPOTHESIS
    else:
        action = "kill_switch"
        flag = LIVE_FLAG
        current = "on"
        target = "off"
        hypothesis = (
            "The live prompt version is losing and there is no safer prompt "
            "version to roll back to, so the safe move is to stop the agent "
            "and hand conversations to a human."
        )

    draft = {
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "action": action,
        "flag": flag,
        "current": current,
        "target": target,
        "metric": "cart_sent",
        "live": {
            "version": live_version,
            "conversions": live.get("conversions", 0),
            "exposures": exposures,
            "rate": live.get("conversion_rate", 0),
        },
        "control": {
            "version": CONTROL_VERSION,
            "conversions": (control or {}).get("conversions", 0),
            "exposures": (control or {}).get("evaluations", 0),
            "rate": (control or {}).get("conversion_rate", 0),
        },
        "win_probability": win_probability,
        "min_exposures": MIN_EXPOSURES,
        "win_probability_threshold": WIN_PROBABILITY_THRESHOLD,
        "hypothesis": hypothesis,
    }
    return draft, "threshold met"


def print_draft(draft: dict[str, Any]) -> None:
    live = draft["live"]
    control = draft["control"]
    title = "DRAFT ROLLBACK" if draft["action"] == "rollback" else "DRAFT KILL SWITCH"
    print(f"\n{title} — {draft['flag']}")
    print(f"  Current:  {draft['current']}")
    print(f"  Target:   {draft['target']}")
    print(f"  Metric:   {draft['metric']}")
    print(f"    {live['version']:<14} {_rate({'evaluations': live['exposures'], 'conversions': live['conversions'], 'conversion_rate': live['rate']})}")
    print(f"    {control['version']:<14} {_rate({'evaluations': control['exposures'], 'conversions': control['conversions'], 'conversion_rate': control['rate']})}")
    print(
        f"  Win probability for {live['version']}: "
        f"{draft['win_probability']:.1%} "
        f"(threshold {draft['win_probability_threshold']:.0%})"
    )
    print(f"  Exposures: {live['exposures']} (minimum {draft['min_exposures']})")
    print(f"  Hypothesis: {draft['hypothesis']}")
    print("  Nothing has been changed. A human must approve.\n")


def poll_once() -> bool:
    try:
        draft, reason = build_draft()
    except Exception as exc:
        print(f"[supervisor] error: {exc}")
        return False

    if draft is None:
        print(f"[supervisor] no action: {reason}")
        return False

    DRAFT_PATH.write_text(json.dumps(draft, indent=2), encoding="utf-8")
    print_draft(draft)
    print(f"[supervisor] draft written to {DRAFT_PATH.name}; run approval.py")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="AGENT GUARD supervisor")
    parser.add_argument("--once", action="store_true", help="check once and exit")
    parser.add_argument("--interval", type=int, default=60, help="seconds between checks")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    if args.once:
        poll_once()
        return

    print(f"[supervisor] watching every {args.interval}s (Ctrl+C to stop)")
    while True:
        poll_once()
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
