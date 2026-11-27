# AGENT GUARD

**A supervisor for AI agents that catches a prompt regression in production, drafts a rollback, waits for a human, applies it through the Flagsmith API, and writes the incident note.**

Built for **Flagsmith Toggle Wars — Track 02: AI Agents and Feature Flags**.

---

## The problem

Shipping a prompt change to a customer-facing agent is a deploy with no rollback. When the new prompt quietly breaks checkout, nobody notices until revenue drops. There is no version to go back to, no metric that says "this got worse", no human in the loop, and no trail of what happened.

AGENT GUARD closes that loop with one multivariate flag, one conversion metric, and a human approval gate.

## What it does

1. **The flag decides behaviour.** The agent's only source of truth is `agent.prompt.version` — a multivariate flag with `v1_good` (control) and `v2_regression` (treatment). No redeploy, no config file, no restart.
2. **Every turn is measured.** Each conversation is logged to `events.jsonl` and mirrored to Flagsmith identity traits, so Flagsmith's experiment endpoint computes `cart_sent` conversion per variant.
3. **The supervisor watches.** Every 60 seconds `supervisor.py` reads the live flag value and the experiment results. If the live variant has **≥ 30 exposures** and a **win probability under 40%**, it writes `draft.json` — a proposed rollback with the metric counts on both sides. **It changes nothing.**
4. **A human approves.** `approval.py` prints the change in plain English (`agent.prompt.version is v2_regression. cart_sent 4/40 (10%) versus v1_good 35/40 (88%). Roll back to v1_good? [y/N]`) and waits. Declines are logged with a reason.
5. **Apply is verified.** `apply.py` PATCHes the feature state through the Flagsmith admin API, **reads the flag back**, and only then writes `incident.md`.

## The regression, concretely

| | `v1_good` | `v2_regression` |
|---|---|---|
| Customer: "I'd like a burger" | Asks which size: Mini Munch / Big Bite / Double Dare / Melted Majesty | Skips the question, guesses **Big Bite Burger** |
| Customer picks a size | Summary with the right SKU | — |
| Customer: "yes" | `cart_sent` fires | Customer says "that's not what I wanted" → no cart |

Same agent code. Same menu. Same model. The only difference is the flag value.

## Architecture

```
                    ┌──────────────────────────────┐
                    │          Flagsmith           │
                    │  agent.prompt.version (MV)   │
                    │  v1_good  ◄──►  v2_regression│
                    │  agent.live (kill switch)    │
                    │  experiment: cart_sent       │
                    └───────▲──────────▲───────────┘
             client API     │          │  admin API (PATCH + read-back)
             (X-Env-Key)    │          │  + experiment results
                            │          │
  customer ──► agent.py ────┘          │
                 │  events.jsonl        │
                 ▼                      │
          supervisor.py ── draft.json ──┤
                 │                      │
                 ▼                      │
            approval.py  (human y/N) ───┘
                 │
                 ▼
             apply.py ──► incident.md
```

## Quickstart

**Prerequisites:** Docker, Python 3.11+.

```bash
# 1. Flagsmith (from the Flagsmith repo)
cd flagsmith && docker compose up -d        # http://localhost:8000

# 2. Bootstrap this project against the fresh instance
cd ../flagsmith-hackathon
pip install -r requirements.txt
python bootstrap_flagsmith.py               # admin user, org, project, env → writes .env
python setup_flagsmith.py                   # the three flags + 50/50 multivariate option

# 3. Generate experiment data (40 conversations per variant)
python demo_prep.py

# 4. Run the incident loop
python supervisor.py --once                 # writes draft.json, changes nothing
python approval.py                          # type y to approve
cat incident.md
```

### Run the agent by hand

```bash
python agent.py
you> I'd like a burger
agent [v2_regression]> Here's your order summary:
1x Big Bite Burger — NGN 6,500
...
```

Flip `agent.prompt.version` to `v1_good` in the Flagsmith dashboard and the very next reply asks for a size — no restart.

## The incident note

`incident.md` is written only after the API read-back confirms the change:

```markdown
# Incident — 2026-11-26 21:14 UTC

- **Tenant:** Orc Chefs
- **Flag:** `agent.prompt.version`
- **From:** `v2_regression`
- **To:** `v1_good`
- **Read-back:** `v1_good`
- **Approved by:** Jeffrey

## Metric

`cart_sent` — 4/40 (10%) for v2_regression versus 35/40 (88%) for v1_good

Win probability for `v2_regression` at decision time: 0.0% (threshold 40%, minimum 30 exposures).

## What the agent said

### v2_regression
> Here's your order summary: 1x Big Bite Burger — NGN 6,500 ...

### v1_good
> Which burger would you like — Mini Munch (NGN 5,000), Big Bite (NGN 6,500), ...

## Hypothesis

v2_regression skips the size question, so customers receive a summary with the
wrong size and abandon before the cart is sent.

## Deliberately not changed

- `agent.live` stayed on: the rollback restored a known-good prompt, so the agent
  did not need to be taken offline.
- `agent.model` was left untouched: the regression was traced to the prompt
  version, not the model.
```

## Flagsmith integration

| Purpose | API |
|---|---|
| Agent reads flags each turn | Client API `GET /api/v1/flags/` with `X-Environment-Key` |
| Agent writes experiment traits | Client API `POST /api/v1/identities/` |
| Supervisor reads live value | Admin API `GET /environments/{key}/featurestates/` |
| Supervisor reads results | Admin API `GET /environments/{key}/experiments/results/?feature=agent.prompt.version` |
| Apply rolls back | Admin API `PATCH /environments/{key}/featurestates/{id}/` |
| Apply verifies | Client API `GET /api/v1/flags/` (read-back) |

Identity traits `exp_agent.prompt.version_variant` and `exp_agent.prompt.version_converted` make the experiment endpoint able to attribute `cart_sent` to the variant that produced it.

## Safety: what it deliberately does not do

- **Never auto-applies.** The supervisor only writes `draft.json`. The only path to a change is a human typing `y`.
- **Never touches `agent.live` during a rollback.** Restoring a known-good prompt is safer than taking the agent offline.
- **Never touches `agent.model`.** The model was not implicated.
- **Never deletes flags or rewrites history.** One PATCH, one read-back, one incident note.
- **No auth, no database, no multi-tenant UI.** Events are an append-only JSONL file; scope is deliberate for a 3-day build.
- **Declines are output too.** A refused rollback is logged with the approver and the reason.

## WhatsApp front end (optional)

The same agent can answer on WhatsApp through a self-hosted Evolution API, with OpenRouter for natural-language understanding. The core demo does **not** depend on this.

```bash
# Evolution API (local Docker) — http://localhost:8080
cd evolution-api && docker compose up -d

# Pair a number (scan qr.png with WhatsApp → Linked devices)
python pair_whatsapp.py

# Run the bridge on :9000 (Evolution webhook → agent → reply)
PORT=9000 python whatsapp_agent.py
```

- `evolution_client.py` — send/receive via Evolution API
- `openrouter_client.py` — optional LLM layer (`OPENROUTER_API_KEY` in `.env`)
- `whatsapp_agent.py` — FastAPI webhook bridge (`POST /webhook/evolution`)
- `llm_agent.py` — LLM-enhanced agent variant

## Repo layout

| File | Role |
|---|---|
| `agent.py` | The customer-support agent; reads the flag every turn |
| `common.py` | Flagsmith client, event log, menu, feature-state PATCH |
| `supervisor.py` | Polls experiment results, drafts a rollback, never applies |
| `approval.py` | Human gate: plain-English prompt, `y/N`, decline logging |
| `apply.py` | PATCH + read-back + `incident.md` |
| `simulate.py` | Scripted conversations for experiment volume |
| `demo_prep.py` | One-shot: 40 conversations per variant + supervisor check |
| `bootstrap_flagsmith.py` | Fresh-instance bootstrap (admin/org/project/env → `.env`) |
| `setup_flagsmith.py` | Idempotent flag creation |
| `pair_whatsapp.py` | Evolution API instance creation + QR pairing |
| `whatsapp_agent.py` | FastAPI bridge for WhatsApp |
| `menu.json` | 30 Orc Chefs items, sizes as SKUs |
| `events.jsonl` | Append-only event log (turn / cart_sent / handoff) |
| `DEMO.md` | 6-segment demo runbook |

## Track 02 mapping

| Requirement | Where |
|---|---|
| Feature flag decides agent behaviour | `agent.prompt.version`, read in `Agent.refresh_flags()` |
| Multivariate flag with control/treatment | `setup_flagsmith.py` (50/50 `v1_good` / `v2_regression`) |
| Conversion metric per variant | `cart_sent` events + Flagsmith identity traits |
| Supervisor detects regression | `supervisor.py` (≥30 exposures, win probability <40%) |
| Human approval gate | `approval.py` (visible in the demo video) |
| Apply via Flagsmith API + confirmation | `apply.py` (PATCH + read-back) |
| Incident note | `incident.md` (tenant, flag, from/to, metric, samples, approver, untouched config) |
| No auto-rollback | The supervisor has no write path at all |

---

Built solo for the 26–29 November 2026 window.
