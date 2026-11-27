"""Apply an approved draft through the Flagsmith API and write the incident note.

This is the only file that changes a flag.  It is called by approval.py after a
human types `y`, or directly for a manual replay.  It always reads the flag back
before claiming success.
"""

from __future__ import annotations

import argparse
import datetime as dt
import getpass
import json
import sys
from typing import Any

from common import (
    DRAFT_PATH,
    INCIDENT_PATH,
    LIVE_FLAG,
    PROMPT_FLAG,
    TENANT,
    get_env_flags,
    patch_feature_state,
    read_events,
)


def _samples(version: str, limit: int = 2) -> list[str]:
    candidates = []
    for row in read_events():
        if (
            row.get("flag_value") == version
            and row.get("event") == "turn"
            and row.get("role") == "agent"
            and row.get("text")
        ):
            candidates.append(row["text"])

    size_questions = [text for text in candidates if "which" in text.lower()]
    summaries = [text for text in candidates if "order summary" in text.lower()]

    picked: list[str] = []
    if size_questions:
        picked.append(size_questions[0])
    if summaries:
        picked.append(summaries[0])
    for text in candidates:
        if len(picked) >= limit:
            break
        if text not in picked:
            picked.append(text)
    return picked[:limit] if picked else ["(no sample captured)"]


def _metric_line(draft: dict[str, Any]) -> str:
    live = draft["live"]
    control = draft["control"]
    return (
        f"{live['conversions']}/{live['exposures']} ({live['rate']:.0f}%) "
        f"for {live['version']} versus "
        f"{control['conversions']}/{control['exposures']} "
        f"({control['rate']:.0f}%) for {control['version']}"
    )


def write_incident(draft: dict[str, Any], approver: str, readback: str) -> None:
    live = draft["live"]
    control = draft["control"]
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        f"# Incident — {now}",
        "",
        f"- **Tenant:** {TENANT}",
        f"- **Flag:** `{draft['flag']}`",
        f"- **From:** `{draft['current']}`",
        f"- **To:** `{draft['target']}`",
        f"- **Read-back:** `{readback}`",
        f"- **Approved by:** {approver}",
        "",
        "## Metric",
        "",
        f"`cart_sent` — {_metric_line(draft)}",
        "",
        f"Win probability for `{live['version']}` at decision time: "
        f"{draft['win_probability']:.1%} "
        f"(threshold {draft['win_probability_threshold']:.0%}, "
        f"minimum {draft['min_exposures']} exposures).",
        "",
        "## What the agent said",
        "",
        f"### {live['version']}",
        "",
    ]
    for sample in _samples(live["version"]):
        lines.append(f"> {sample}")
        lines.append("")
    lines.append(f"### {control['version']}")
    lines.append("")
    for sample in _samples(control["version"]):
        lines.append(f"> {sample}")
        lines.append("")

    lines.extend(
        [
            "## Hypothesis",
            "",
            draft["hypothesis"],
            "",
            "## Deliberately not changed",
            "",
        ]
    )
    if draft["action"] == "rollback":
        lines.extend(
            [
                "- `agent.live` stayed on: the rollback restored a known-good "
                "prompt, so the agent did not need to be taken offline.",
                "- `agent.model` was left untouched: the regression was traced "
                "to the prompt version, not the model.",
            ]
        )
    else:
        lines.extend(
            [
                "- `agent.prompt.version` was left untouched: there was no "
                "safer prompt version to move to, so stopping the agent was "
                "the only safe change.",
                "- `agent.model` was left untouched: it was not implicated.",
            ]
        )
    lines.append("")

    INCIDENT_PATH.write_text("\n".join(lines), encoding="utf-8")


def apply_draft(draft: dict[str, Any], approver: str) -> str:
    if draft["action"] == "rollback":
        patch_feature_state(PROMPT_FLAG, value=draft["target"])
        flags = get_env_flags()
        readback = str(flags.get(PROMPT_FLAG, {}).get("value"))
        if readback != draft["target"]:
            raise RuntimeError(
                f"read-back mismatch: expected {draft['target']!r}, got {readback!r}"
            )
    elif draft["action"] == "kill_switch":
        patch_feature_state(LIVE_FLAG, enabled=False)
        flags = get_env_flags()
        readback = "off" if not flags.get(LIVE_FLAG, {}).get("enabled", True) else "on"
        if readback != "off":
            raise RuntimeError("read-back mismatch: agent.live is still on")
    else:
        raise ValueError(f"unknown draft action: {draft['action']!r}")

    write_incident(draft, approver, readback)
    return readback


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply the approved draft")
    parser.add_argument("--draft", default=str(DRAFT_PATH))
    parser.add_argument("--approver", default=None)
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    draft = json.loads(open(args.draft, encoding="utf-8").read())
    approver = args.approver or getpass.getuser()
    readback = apply_draft(draft, approver)
    print(f"Applied {draft['flag']}: {draft['current']} -> {draft['target']}")
    print(f"Read-back: {readback}")
    print(f"Incident written to {INCIDENT_PATH.name}")


if __name__ == "__main__":
    main()
