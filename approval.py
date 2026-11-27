"""The human gate.

Reads draft.json, prints the change in plain English, and waits for y/N.
`yes` applies the change through apply.py.  `no` logs the decline with a reason
and changes nothing.  Declines are output too.
"""

from __future__ import annotations

import datetime as dt
import getpass
import json
import os
import sys
from typing import Any

from apply import apply_draft
from common import DECLINES_PATH, DRAFT_PATH


def _prompt_text(draft: dict[str, Any]) -> str:
    live = draft["live"]
    control = draft["control"]
    metric = (
        f"cart_sent {live['conversions']}/{live['exposures']} "
        f"({live['rate']:.0f}%) versus {control['version']} "
        f"{control['conversions']}/{control['exposures']} "
        f"({control['rate']:.0f}%)"
    )
    if draft["action"] == "rollback":
        return (
            f"{draft['flag']} is {draft['current']}. {metric}. "
            f"Roll back to {draft['target']}? [y/N]"
        )
    return (
        f"{draft['flag']} is {draft['current']}. {metric}. "
        f"No safer prompt version was identified. Turn the agent off? [y/N]"
    )


def _log_decline(draft: dict[str, Any], reason: str, approver: str) -> None:
    row = {
        "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
        "flag": draft["flag"],
        "current": draft["current"],
        "target": draft["target"],
        "reason": reason,
        "approver": approver,
    }
    with DECLINES_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    if not DRAFT_PATH.exists():
        sys.exit("No draft.json. Run `python supervisor.py --once` first.")

    draft = json.loads(DRAFT_PATH.read_text(encoding="utf-8"))
    approver = os.getenv("APPROVER") or getpass.getuser()

    print("\nAGENT GUARD — approval required")
    print(f"Approver: {approver}")
    print(f"\n{_prompt_text(draft)}\n")

    answer = input().strip().lower()
    if answer in ("y", "yes"):
        readback = apply_draft(draft, approver)
        print(f"\nApplied. Read-back: {readback}")
        print("Incident note written to incident.md")
        return

    reason = input("Reason for declining (logged): ").strip() or "no reason given"
    _log_decline(draft, reason, approver)
    print("Declined. Nothing changed.")


if __name__ == "__main__":
    main()
