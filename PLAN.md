# Plan: Flagsmith Toggle Wars — Track 02

## Goal
Supervisor catches prompt regression on live agent, proposes rollback, human approves, applies via Flagsmith API, writes incident note.

## Components
1. `menu.json` — 30 items (name, price, available, sold_out, prep_time_minutes, sizes as SKUs)
2. `agent.py` — reads config + prompt version from Flagsmith, replies, logs events
3. `events.jsonl` — ts, conversation_id, flag_value, event (turn/cart_sent/handoff)
4. `supervisor.py` — every 60s pulls experiment results, drafts rollback if win prob <40% & >=30 exposures
5. `approval.py` — prints change in plain English, reads y/N
6. `apply.py` — PATCHes flag via API, confirms read-back, writes incident.md

## Flags (in Flagsmith)
- `agent.prompt.version`: multivariate, v1_good (control), v2_regression (treatment)
- `agent.live`: boolean kill switch
- `agent.model`: string (unused in demo)

## Metric
`cart_sent` fires once per conversation when agent produces accepted order summary. v2 drops ask-for-size, carts stop.

## Current status (Fri 27 Nov)
- Core loop built and verified E2E on the old Docker Desktop daemon
- Docker Desktop engine broke (500s); moved to **native dockerd inside WSL2 Ubuntu**
  - IPv6 disabled in WSL (`/etc/sysctl.d/99-disable-ipv6.conf`) — fixed registry TLS timeouts
  - compose v2.40.3 installed at `/usr/local/bin/docker-compose`
  - `max-concurrent-downloads=2` in `/etc/docker/daemon.json`
- Fresh Flagsmith DB → `bootstrap_flagsmith.py` written (admin/org/project/env → `.env`)
- `pair_whatsapp.py` written for Evolution pairing
- `README.md` written
- `scripts/up_flagsmith.sh`, `scripts/up_evolution.sh` retry CDN timeouts
- Python deps for the bridge installed in WSL (fastapi, uvicorn, httpx, requests, dotenv)
- Waiting on: flagsmith + evolution-api images (CDN timeouts, retry loops running)

## Next
1. Flagsmith up → `python bootstrap_flagsmith.py` → `python setup_flagsmith.py` → `python demo_prep.py`
2. Evolution up → create instance + pair WhatsApp (`python pair_whatsapp.py`)
3. Set `OPENROUTER_API_KEY`, run bridge in WSL (`PORT=9000 python3 whatsapp_agent.py`), test end-to-end
4. Record demo video with `DEMO.md`
5. Init git repo, push public GitHub, submit before 15:30 WAT Sunday
