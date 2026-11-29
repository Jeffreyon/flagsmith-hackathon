"""Shared plumbing for AGENT GUARD.

Everything that talks to Flagsmith, reads the menu, or appends to the event
log lives here so the agent, supervisor, and apply step stay small.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parent


def load_env(path: Path | None = None) -> None:
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_env()

FLAGSMITH_URL = os.getenv("FLAGSMITH_URL", "http://localhost:8000/api/v1").rstrip("/")
ENV_KEY = os.getenv("FLAGSMITH_ENV_KEY", "")
ADMIN_TOKEN = os.getenv("FLAGSMITH_ADMIN_TOKEN", "")
PROJECT_ID = os.getenv("FLAGSMITH_PROJECT_ID", "1")
TENANT = os.getenv("TENANT", "Orc Chefs")
EVENTS_PATH = Path(os.getenv("EVENTS_PATH", str(ROOT / "events.jsonl")))
DRAFT_PATH = Path(os.getenv("DRAFT_PATH", str(ROOT / "draft.json")))
INCIDENT_PATH = Path(os.getenv("INCIDENT_PATH", str(ROOT / "incident.md")))
DECLINES_PATH = Path(os.getenv("DECLINES_PATH", str(ROOT / "declines.jsonl")))
MENU_PATH = Path(os.getenv("MENU_PATH", str(ROOT / "menu.json")))

PROMPT_FLAG = "agent.prompt.version"
LIVE_FLAG = "agent.live"
MODEL_FLAG = "agent.model"
CONTROL_VERSION = "v1_good"
TREATMENT_VERSION = "v2_regression"
MIN_EXPOSURES = 30
WIN_PROBABILITY_THRESHOLD = 0.40


def _admin_headers() -> dict[str, str]:
    if not ADMIN_TOKEN:
        raise RuntimeError("FLAGSMITH_ADMIN_TOKEN is not set (see .env)")
    scheme = "Api-Key" if "." in ADMIN_TOKEN else "Token"
    return {"Authorization": f"{scheme} {ADMIN_TOKEN}"}


def _sdk_headers() -> dict[str, str]:
    if not ENV_KEY:
        raise RuntimeError("FLAGSMITH_ENV_KEY is not set (see .env)")
    return {"X-Environment-Key": ENV_KEY}


def admin_api(method: str, path: str, **kwargs: Any) -> Any:
    response = requests.request(
        method,
        f"{FLAGSMITH_URL}{path}",
        headers=_admin_headers(),
        timeout=15,
        **kwargs,
    )
    response.raise_for_status()
    return response.json() if response.text else None


def sdk_api(method: str, path: str, **kwargs: Any) -> Any:
    response = requests.request(
        method,
        f"{FLAGSMITH_URL}{path}",
        headers=_sdk_headers(),
        timeout=15,
        **kwargs,
    )
    response.raise_for_status()
    return response.json() if response.text else None


def get_env_flags() -> dict[str, dict[str, Any]]:
    """Flags as the agent sees them: one environment, one config shape."""
    flags = sdk_api("GET", "/flags/")
    out: dict[str, dict[str, Any]] = {}
    for flag in flags:
        name = flag["feature"]["name"]
        out[name] = {
            "enabled": flag.get("enabled", False),
            "value": flag.get("feature_state_value", flag.get("value")),
            "description": flag["feature"].get("description", ""),
        }
    return out


def get_identity_flags(identifier: str) -> dict[str, dict[str, Any]]:
    payload = sdk_api("GET", f"/identities/?identifier={identifier}")
    out: dict[str, dict[str, Any]] = {}
    for flag in payload.get("flags", []):
        name = flag["feature"]["name"]
        out[name] = {
            "enabled": flag.get("enabled", False),
            "value": flag.get("feature_state_value", flag.get("value")),
            "reason": flag.get("reason"),
        }
    return out


def set_traits(identifier: str, traits: dict[str, Any]) -> None:
    body = {
        "identifier": identifier,
        "traits": [
            {"trait_key": key, "trait_value": value}
            for key, value in traits.items()
        ],
    }
    sdk_api("POST", "/identities/", json=body)


def feature_id(feature_name: str) -> int:
    data = admin_api("GET", f"/projects/{PROJECT_ID}/features/")
    for feature in data.get("results", []):
        if feature["name"] == feature_name:
            return feature["id"]
    raise KeyError(f"feature {feature_name!r} not found in project {PROJECT_ID}")


def get_feature_state(feature_name: str) -> dict[str, Any]:
    fid = feature_id(feature_name)
    data = admin_api("GET", f"/environments/{ENV_KEY}/featurestates/")
    for state in data.get("results", []):
        if state["feature"] == fid and state.get("identity") is None:
            return state
    raise KeyError(f"no environment feature state for {feature_name!r}")


def patch_feature_state(
    feature_name: str,
    *,
    value: Any = None,
    enabled: bool | None = None,
) -> dict[str, Any]:
    state = get_feature_state(feature_name)
    body: dict[str, Any] = {}
    if value is not None:
        body["feature_state_value"] = value
    if enabled is not None:
        body["enabled"] = enabled
    admin_api("PATCH", f"/environments/{ENV_KEY}/featurestates/{state['id']}/", json=body)
    return get_feature_state(feature_name)


def get_live_version() -> str:
    flags = get_env_flags()
    return str(flags.get(PROMPT_FLAG, {}).get("value") or CONTROL_VERSION)


def get_experiment_results() -> dict[str, Any]:
    return admin_api(
        "GET",
        f"/environments/{ENV_KEY}/experiments/results/?feature={PROMPT_FLAG}",
    )


def append_event(
    conversation_id: str,
    flag_value: str,
    event: str,
    **extra: Any,
) -> None:
    row = {
        "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
        "conversation_id": conversation_id,
        "flag_value": flag_value,
        "event": event,
    }
    row.update(extra)
    with EVENTS_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_events() -> list[dict[str, Any]]:
    if not EVENTS_PATH.exists():
        return []
    rows = []
    for line in EVENTS_PATH.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def load_menu() -> list[dict[str, Any]]:
    return json.loads(MENU_PATH.read_text(encoding="utf-8"))


def money(amount: int) -> str:
    return f"NGN {amount:,}"
