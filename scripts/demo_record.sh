#!/usr/bin/env bash
# Demo recording script — run each section, narrate the talk track.
# Target: 2–3 minutes total.

# Use python3 in WSL, python on Windows
PY=python3
command -v $PY >/dev/null 2>&1 || PY=python

set -eu

echo "=== 0. One-time setup (already done) ==="
echo "Flags: agent.prompt.version (v1_good / v2_regression), agent.live, agent.model"
echo "URLs: Flagsmith http://localhost:8000 | Evolution http://localhost:8080 | Bridge :9000"
echo "Paired: +234 906 086 9498 (AI Optics)"
echo

# 1. Show the problem (0:00–0:15)
echo "=== 1. Show the problem ==="
echo 'Talk track: "One prompt change goes live to every client at once. No versioning, no rollback, no trail."'
grep -n "agent.prompt.version" agent.py common.py | head -5
echo

# 2. Agent answers under v2_regression (show regression) (0:15–0:45)
echo "=== 2. Agent under v2_regression — regression visible ==="
$PY -c "from common import patch_feature_state; patch_feature_state('agent.prompt.version', value='v2_regression')"
$PY agent.py --message "I'd like a burger"
echo "Talk track: v2 skips the size question. Customers get the wrong size and abandon."
echo

# 3. Agent answers under v1_good (show correct) (0:45–1:05)
echo "=== 3. Flip to v1_good — correct behaviour restored ==="
$PY -c "from common import patch_feature_state; patch_feature_state('agent.prompt.version', value='v1_good')"
$PY agent.py --message "I'd like a burger"
echo "Talk track: Same agent code, same menu, same model. Only the flag changed."
echo

# 4. Supervisor spots it, prints draft, human types y (1:05–1:35)
echo "=== 4. Supervisor drafts rollback; human approval gate ==="
$PY -c "from common import patch_feature_state; patch_feature_state('agent.prompt.version', value='v2_regression')"
$PY supervisor.py --once
echo
echo "Now the human gate — this is what the demo video must show:"
echo '$PY approval.py'
echo 'Prompt: "agent.prompt.version is v2_regression. cart_sent 8/41 (20%) versus v1_good 37/43 (86%). Roll back to v1_good? [y/N]"'
echo "Type: y"
echo

# 5. Flag flips back, carts resume, incident note (1:35–2:10)
echo "=== 5. Apply + read-back + incident.md ==="
echo "Apply runs PATCH + read-back, writes incident.md:"
cat incident.md
echo

# 6. WhatsApp bridge — live test (2:10–2:40)
echo "=== 6. WhatsApp end-to-end (optional bonus) ==="
echo "Bridge at :9000 receives Evolution webhooks, runs agent, replies."
echo "Test endpoint:"
$PY -c "
import requests, json
r = requests.post('http://localhost:9000/webhook/test', json={'phone':'2349060869498','message':'I would like a burger'}, timeout=30)
print(json.dumps(r.json(), indent=1)[:400])
"
echo "Paired number: +234 906 086 9498 (scan qr.png)"
echo "Live inbound from other phone → agent replies via Evolution API"
echo

echo "=== DONE ==="