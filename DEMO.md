# AGENT GUARD — Demo Runbook

**Time: ~2–3 minutes**  
**Prereq:** Flagsmith running at `http://localhost:8000` (Docker), `.env` configured

---

## 0. One-time setup (run once)

```bash
cd flagsmith-hackathon
python setup_flagsmith.py
```

Creates three flags with descriptions:
- `agent.prompt.version` (multivariate, v1_good / v2_regression, 50/50)
- `agent.live` (boolean kill switch)
- `agent.model` (string, unused)

---

## 1. Show the problem (0:00–0:15)

**Talk track:** "One prompt change goes live to every client at once. No versioning, no rollback, no trail."

```bash
# Show the flag is the ONLY thing deciding behaviour
grep -n "agent.prompt.version" agent.py common.py
```

---

## 2. Agent answers, cart sent under v1 (0:15–0:45)

```bash
# Ensure clean state
python -c "from common import patch_feature_state; patch_feature_state('agent.prompt.version', value='v1_good')"

# Run a quick interactive conversation
python agent.py
# Type: "I'd like a burger"
# Agent asks: "Which burger — Mini Munch, Big Bite, Double Dare, Melted Majesty?"
# Type: "Big Bite Burger"
# Agent shows summary → Type: "Yes"
# Agent: "Order sent to the kitchen."
# Ctrl+C to exit
```

---

## 3. Flip to v2 in Flagsmith dashboard, carts stop (0:45–1:05)

1. Open `http://localhost:8000` → Environments → Development → Features
2. Find `agent.prompt.version` → Change value to `v2_regression` → Save
3. Back to terminal:

```bash
python agent.py
# Type: "I'd like a burger"
# Agent immediately shows summary with WRONG size (Big Bite)
# Type: "That's wrong, I wanted Mini Munch"
# Agent hands off
# Ctrl+C
```

**Talk track:** "v2 skips the size question. Customers get the wrong size and abandon."

---

## 4. Supervisor spots it, prints draft, human types y (1:05–1:35)

```bash
# Generate volume so supervisor has data (≥30 exposures each)
python simulate.py --count 40 --seed 1 --label v1_good --delay 0.01
python -c "from common import patch_feature_state; patch_feature_state('agent.prompt.version', value='v2_regression')"
python simulate.py --count 40 --seed 2 --label v2_regression --delay 0.01

# Run supervisor (checks once)
python supervisor.py --once
# Output shows: DRAFT ROLLBACK, win probability 0.0%, metric counts

# Human approval gate
python approval.py
# Prompt: "agent.prompt.version is v2_regression. cart_sent X/Y (Z%) versus v1_good A/B (C%). Roll back to v1_good? [y/N]"
# Type: y
```

---

## 5. Flag flips back on screen, carts resume, incident note shown (1:35–2:10)

```bash
# Verify flag flipped back in Flagsmith dashboard (refresh Features page)
# OR via CLI:
python -c "from common import get_env_flags; f=get_env_flags(); print(f['agent.prompt.version']['value'])"
# → v1_good

# Prove carts work again
python agent.py
# Type: "I'd like a burger" → asks size → "Mini Munch Burger" → summary → "Yes" → cart sent
# Ctrl+C

# Show incident note
cat incident.md
```

**Talk track:** "Rollback applied via API, read-back confirmed, incident written with metric, samples, hypothesis, and what we deliberately didn't change."

---

## 6. Why this matters (2:10–2:30)

**Talk track:** "Running agents for clients means one bad prompt change breaks fifty businesses at once. This gives you: versioning via Flagsmith, experiment-driven detection, human-in-the-loop rollback, and an audit trail. Delete Flagsmith and there's no versioning, no experiment, no rollback, no trail."

---

## Quick reset between takes

```bash
# Reset events, draft, incident
rm events.jsonl draft.json incident.md declines.jsonl 2>nul

# Reset flag to v1_good
python -c "from common import patch_feature_state; patch_feature_state('agent.prompt.version', value='v1_good')"
```

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `FLAGSMITH_ADMIN_TOKEN` not set | Check `.env` exists and has the token |
| Supervisor: "no experiment data" | Run simulate.py for both variants first |
| Win probability not computed | Need ≥30 exposures per variant |
| Agent says "could not read Flagsmith" | Ensure Docker container is running (`docker ps`) |
| Port 8000 busy | `docker stop $(docker ps -q --filter ancestor=flagsmith/flagsmith)` then restart |