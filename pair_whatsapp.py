"""Pair a WhatsApp number with the local Evolution API.

Usage:
    python pair_whatsapp.py            # create instance + save QR to qr.png
    python pair_whatsapp.py --status   # just check connection state

Scan qr.png with WhatsApp (Linked devices) on the phone that should
host the AGENT GUARD demo number.
"""

from __future__ import annotations

import base64
import os
import sys
import time
from pathlib import Path

import requests

from common import load_env

load_env()

BASE = os.getenv("EVOLUTION_API_URL", "http://localhost:8080").rstrip("/")
API_KEY = os.getenv("EVOLUTION_API_KEY", "")
INSTANCE = os.getenv("EVOLUTION_INSTANCE_NAME", "local-instance")
HEADERS = {"apikey": API_KEY, "Content-Type": "application/json"}
ROOT = Path(__file__).resolve().parent


def state() -> str:
    try:
        r = requests.get(
            f"{BASE}/instance/connectionState/{INSTANCE}", headers=HEADERS, timeout=15
        )
        if r.status_code == 404:
            return "missing"
        r.raise_for_status()
        data = r.json()
        inst = data.get("instance", data)
        return inst.get("state", "unknown")
    except requests.RequestException as exc:
        return f"error: {exc}"


def create_instance() -> None:
    payload = {
        "instanceName": INSTANCE,
        "qrcode": True,
        "integration": "WHATSAPP-BAILEYS",
    }
    r = requests.post(f"{BASE}/instance/create", json=payload, headers=HEADERS, timeout=30)
    if r.status_code in (200, 201):
        print(f"[pair] instance created: {INSTANCE}")
        return
    body = r.text[:300]
    if "already" in body.lower() or r.status_code == 403:
        print(f"[pair] instance exists: {INSTANCE}")
        return
    print(f"[pair] create returned {r.status_code}: {body}")


def fetch_qr() -> str | None:
    r = requests.get(f"{BASE}/instance/connect/{INSTANCE}", headers=HEADERS, timeout=30)
    if r.status_code != 200:
        print(f"[pair] connect returned {r.status_code}: {r.text[:300]}")
        return None
    data = r.json()
    b64 = data.get("base64") or data.get("qrcode", {}).get("base64")
    if not b64:
        print(f"[pair] no QR in response: {list(data)[:8]}")
        return None
    if "," in b64:
        b64 = b64.split(",", 1)[1]
    out = ROOT / "qr.png"
    out.write_bytes(base64.b64decode(b64))
    print(f"[pair] QR saved to {out}")
    code = data.get("pairingCode") or data.get("code")
    if code:
        print(f"[pair] pairing code: {code}")
    return str(out)


def main() -> None:
    if "--status" in sys.argv:
        print(f"[pair] state: {state()}")
        return

    st = state()
    print(f"[pair] current state: {st}")

    if st != "open" and "--keep" not in sys.argv:
        # A stale instance in "connecting" state never re-emits a QR, so start clean.
        r = requests.delete(
            f"{BASE}/instance/delete/{INSTANCE}", headers=HEADERS, params={"force": "true"}, timeout=30
        )
        print(f"[pair] delete stale instance: {r.status_code}")
        time.sleep(2)

    if state() == "missing":
        create_instance()

    if state() != "open":
        # The QR arrives through the qrcode.updated webhook, which the bridge
        # writes to qr.png. Give it a few seconds, then fall back to /connect.
        print("[pair] waiting for QR webhook...")
        qr_path = ROOT / "qr.png"
        for _ in range(10):
            if qr_path.exists() and (time.time() - qr_path.stat().st_mtime) < 120:
                print(f"[pair] QR saved to {qr_path}")
                break
            time.sleep(2)
        else:
            fetch_qr()
        print("[pair] scan qr.png with WhatsApp > Linked devices")
        print("[pair] waiting up to 5 minutes for connection...")
        for i in range(60):
            time.sleep(5)
            st = state()
            if st == "open":
                print("[pair] CONNECTED")
                return
            if i % 6 == 0:
                print(f"[pair] state: {st}")
        print("[pair] timed out — run again with --status or re-run to get a fresh QR")
    else:
        print("[pair] already connected")


if __name__ == "__main__":
    main()
