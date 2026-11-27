"""Bootstrap a fresh Flagsmith instance for AGENT GUARD.

Creates (idempotently):
  1. First admin user (via /auth/register/, falls back to /auth/login/)
  2. Organisation "AGENT GUARD"
  3. Project "Orc Chefs" (Flagsmith auto-creates the Development environment)
  4. Rewrites .env with the project id, environment key and auth token

Run after a fresh `docker-compose up` on an empty database:
    python bootstrap_flagsmith.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"

BASE = os.getenv("FLAGSMITH_URL", "http://localhost:8000/api/v1").rstrip("/")
EMAIL = os.getenv("FLAGSMITH_ADMIN_EMAIL", "admin@agentguard.local")
PASSWORD = os.getenv("FLAGSMITH_ADMIN_PASSWORD", "agentguard-demo-2026")
ORG_NAME = "AGENT GUARD"
PROJECT_NAME = "Orc Chefs"


def load_env() -> None:
    if not ENV_PATH.exists():
        return
    for raw in ENV_PATH.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def save_env(values: dict[str, str]) -> None:
    lines = ENV_PATH.read_text().splitlines() if ENV_PATH.exists() else []
    seen = set()
    out = []
    for raw in lines:
        if "=" in raw and not raw.strip().startswith("#"):
            key = raw.split("=", 1)[0].strip()
            if key in values:
                out.append(f"{key}={values[key]}")
                seen.add(key)
                continue
        out.append(raw)
    for key, value in values.items():
        if key not in seen:
            out.append(f"{key}={value}")
    ENV_PATH.write_text("\n".join(out) + "\n")


def main() -> None:
    load_env()
    global BASE, EMAIL, PASSWORD

    BASE = os.getenv("FLAGSMITH_URL", BASE).rstrip("/")
    EMAIL = os.getenv("FLAGSMITH_ADMIN_EMAIL", EMAIL)
    PASSWORD = os.getenv("FLAGSMITH_ADMIN_PASSWORD", PASSWORD)

    print(f"Flagsmith: {BASE}")

    # 1. Get an auth token (register first user, else login)
    token = None
    r = requests.post(
        f"{BASE}/auth/register/",
        json={"email": EMAIL, "password": PASSWORD, "first_name": "Agent", "last_name": "Guard"},
        timeout=20,
    )
    if r.ok:
        print("registered first admin user")
        token = r.json().get("token")
    else:
        print(f"register skipped ({r.status_code}); trying login")

    if not token:
        r = requests.post(f"{BASE}/auth/login/", json={"email": EMAIL, "password": PASSWORD}, timeout=20)
        if not r.ok:
            sys.exit(
                f"login failed: {r.status_code} {r.text[:300]}\n"
                "If the database is fresh, create the admin user first:\n"
                "  docker exec -e DJANGO_SUPERUSER_EMAIL=... -e DJANGO_SUPERUSER_PASSWORD=... \\\n"
                "    flagsmith-flagsmith-1 python manage.py createsuperuser --noinput \\\n"
                "    --first_name Agent --last_name Guard --sign_up_type NO_INVITE"
            )
        payload = r.json()
        token = payload.get("token") or payload.get("key")
    print("auth token acquired")

    auth = {"Authorization": f"Token {token}", "Content-Type": "application/json"}

    # 2. Organisation
    orgs = requests.get(f"{BASE}/organisations/", headers=auth, timeout=20).json()
    orgs = orgs.get("results", orgs) if isinstance(orgs, dict) else orgs
    org = next((o for o in orgs if o["name"] == ORG_NAME), None)
    if org:
        print(f"org exists: {ORG_NAME} (id={org['id']})")
    else:
        r = requests.post(f"{BASE}/organisations/", json={"name": ORG_NAME}, headers=auth, timeout=20)
        r.raise_for_status()
        org = r.json()
        print(f"org created: {ORG_NAME} (id={org['id']})")

    # 3. Project (auto-creates Development environment)
    projects = requests.get(f"{BASE}/projects/", headers=auth, timeout=20).json()
    projects = projects.get("results", projects) if isinstance(projects, dict) else projects
    project = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if project:
        print(f"project exists: {PROJECT_NAME} (id={project['id']})")
    else:
        r = requests.post(
            f"{BASE}/projects/",
            json={"name": PROJECT_NAME, "organisation": org["id"]},
            headers=auth,
            timeout=20,
        )
        r.raise_for_status()
        project = r.json()
        print(f"project created: {PROJECT_NAME} (id={project['id']})")

    # 4. Environment (Development) + API key
    envs = requests.get(f"{BASE}/environments/", headers=auth, params={"project": project["id"]}, timeout=20).json()
    envs = envs.get("results", envs) if isinstance(envs, dict) else envs
    env = next((e for e in envs if e["name"] == "Development"), None)
    if not env:
        r = requests.post(
            f"{BASE}/environments/",
            json={"name": "Development", "project": project["id"]},
            headers=auth,
            timeout=20,
        )
        r.raise_for_status()
        env = r.json()
        print(f"environment created: Development (id={env['id']})")
    else:
        print(f"environment exists: Development (id={env['id']})")

    env_key = env["api_key"]
    print(f"environment key: {env_key}")

    # 5. Persist to .env
    save_env(
        {
            "FLAGSMITH_ADMIN_TOKEN": token,
            "FLAGSMITH_PROJECT_ID": str(project["id"]),
            "FLAGSMITH_ENV_KEY": env_key,
            "FLAGSMITH_ENV_ID": str(env["id"]),
            "FLAGSMITH_ENV_NAME": env["name"],
            "FLAGSMITH_PROJECT_NAME": project["name"],
            "FLAGSMITH_ADMIN_EMAIL": EMAIL,
            "FLAGSMITH_ADMIN_PASSWORD": PASSWORD,
        }
    )
    print(".env updated")


if __name__ == "__main__":
    main()
