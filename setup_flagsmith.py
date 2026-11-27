"""Configure the Flagsmith flags for the AGENT GUARD demo.

Idempotent: safe to run repeatedly. Uses the admin API token in .env.
"""

import os
import sys

import requests

URL = os.getenv("FLAGSMITH_URL", "http://localhost:8000/api/v1").rstrip("/")
TOKEN = os.getenv("FLAGSMITH_ADMIN_TOKEN", "")
PROJECT_ID = os.getenv("FLAGSMITH_PROJECT_ID", "1")
ENV_KEY = os.getenv("FLAGSMITH_ENV_KEY", "")


def load_env(path=".env"):
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def headers():
    scheme = "Api-Key" if "." in TOKEN else "Token"
    return {"Authorization": f"{scheme} {TOKEN}", "Content-Type": "application/json"}


def api(method, path, **kwargs):
    r = requests.request(method, f"{URL}{path}", headers=headers(), timeout=15, **kwargs)
    if not r.ok:
        print(f"HTTP {r.status_code} {method} {path}: {r.text[:500]}")
        r.raise_for_status()
    return r.json() if r.text else None


def list_features():
    data = api("GET", f"/projects/{PROJECT_ID}/features/")
    return data.get("results", data if isinstance(data, list) else [])


DESCRIPTIONS = {
    "agent.prompt.version": (
        "Which prompt version the customer-support agent runs. "
        "v1_good asks for size before an order summary; v2_regression skips the size step. "
        "Only the AGENT GUARD supervisor may propose a change; a human must approve it. "
        "No one flips this by hand during an incident."
    ),
    "agent.live": (
        "Master kill switch for the customer-support agent. When off, the agent stops "
        "answering and hands every conversation to a human. The supervisor may propose "
        "turning it off when it cannot identify a safer rollback. A human must approve."
    ),
    "agent.model": (
        "Model identifier the agent calls. Present so the config shape is honest; unused "
        "in this demo. Only the platform owner may change it."
    ),
}

FEATURES = [
    {
        "name": "agent.prompt.version",
        "type": "MULTIVARIATE",
        "default_enabled": True,
        "initial_value": "v1_good",
        "description": DESCRIPTIONS["agent.prompt.version"],
        "multivariate_options": [
            {
                "type": "unicode",
                "string_value": "v2_regression",
                "default_percentage_allocation": 50,
            }
        ],
    },
    {
        "name": "agent.live",
        "type": "STANDARD",
        "default_enabled": True,
        "initial_value": None,
        "description": DESCRIPTIONS["agent.live"],
    },
    {
        "name": "agent.model",
        "type": "STANDARD",
        "default_enabled": True,
        "initial_value": "gpt-4o-mini",
        "description": DESCRIPTIONS["agent.model"],
    },
]


def ensure_feature(spec):
    existing = {f["name"]: f for f in list_features()}
    if spec["name"] in existing:
        feature = existing[spec["name"]]
        api(
            "PATCH",
            f"/projects/{PROJECT_ID}/features/{feature['id']}/",
            json={"description": spec["description"]},
        )
        print(f"updated  {spec['name']} (id={feature['id']})")
    else:
        feature = api("POST", f"/projects/{PROJECT_ID}/features/", json=spec)
        print(f"created  {spec['name']} (id={feature['id']})")

    if spec["name"] == "agent.prompt.version":
        detail = api("GET", f"/projects/{PROJECT_ID}/features/{feature['id']}/")
        options = detail.get("multivariate_options") or []
        if not any(o.get("string_value") == "v2_regression" for o in options):
            api(
                "POST",
                f"/projects/{PROJECT_ID}/features/{feature['id']}/mv-options/",
                json={
                    "type": "unicode",
                    "string_value": "v2_regression",
                    "default_percentage_allocation": 50,
                },
            )
            print("created  mv-option v2_regression @ 50%")
        else:
            print("exists   mv-option v2_regression")
    return feature


def show_env_flags():
    r = requests.get(
        f"{URL}/flags/",
        headers={"X-Environment-Key": ENV_KEY},
        timeout=15,
    )
    r.raise_for_status()
    print("\nEnvironment flags:")
    for f in r.json():
        name = f["feature"]["name"]
        value = f.get("feature_state_value", f.get("value"))
        enabled = f.get("enabled")
        print(f"  {name:24} enabled={enabled!s:5} value={value!r}")
    return r.json()


def main():
    load_env()
    global URL, TOKEN, PROJECT_ID, ENV_KEY
    URL = os.getenv("FLAGSMITH_URL", URL).rstrip("/")
    TOKEN = os.getenv("FLAGSMITH_ADMIN_TOKEN", TOKEN)
    PROJECT_ID = os.getenv("FLAGSMITH_PROJECT_ID", PROJECT_ID)
    ENV_KEY = os.getenv("FLAGSMITH_ENV_KEY", ENV_KEY)

    if not TOKEN or not ENV_KEY:
        sys.exit("FLAGSMITH_ADMIN_TOKEN and FLAGSMITH_ENV_KEY must be set in .env")

    print(f"Flagsmith: {URL} | project={PROJECT_ID} | env={os.getenv('FLAGSMITH_ENV_NAME')}")
    for spec in FEATURES:
        ensure_feature(spec)
    show_env_flags()


if __name__ == "__main__":
    main()
