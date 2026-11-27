# Local Evolution API Setup (Docker + Baileys)

Run Evolution API locally for WhatsApp integration during development.

## Prerequisites

- Docker + Docker Compose installed
- Git
- 2GB+ RAM minimum

## Quick Start (Docker Compose)

```bash
cd flagsmith-hackathon

# Clone Evolution API repo (lightweight fork for demo)
git clone https://github.com/EvolutionAPI/evolution-api.git

cd evolution-api

# Or use the official image from Docker Hub
docker run -d \
  --name evolution-api \
  -p 8080:8080 \
  -e WAIT_FOR=postgres,rabbitmq,mysql \
  -e LOG_LEVEL=warning \
  -e INSTANCE_NAME=local-instance \
  -e QRCODE=true \
  -e INTEGRATION=WHATSAPP-BAILEYS \
  ghcr.io/evolutionapi/evolution-api:latest
```

## Full Docker Compose (with Postgres for stats)

```yaml
# evolution-docker-compose.yml
version: "3.8"

services:
  evolution:
    image: ghcr.io/evolutionapi/evolution-api:latest
    container_name: evolution-api
    restart: unless-stopped
    ports:
      - "8080:8080"
    environment:
      WAIT_FOR: ""
      LOG_LEVEL: "warning"
      INSTANCE_NAME: "local-instance"
      QRCODE: "true"
      INTEGRATION: "WHATSAPP-BAILEYS"
      # Optional: enable stats/dashboards
      # POSTGRES_URL: "postgresql://postgres:postgres@db:5432/evolution"
    volumes:
      - evolution-data:/data

volumes:
  evolution-data:
```

```bash
docker-compose up -d
```

### Verify it started:

```bash
curl -X POST http://localhost:8080/instance/create \
  -H "apikey: " \
  -H "Content-Type: application/json" \
  -d '{"instanceName":"local-instance","qrcode":true,"integration":"WHATSAPP-BAILEYS"}'
```

### Check connection state (will show QR code):

```bash
curl http://localhost:8080/instance/connectionState/local-instance
```

## WhatsApp Pairing

1. Run the command above → you'll get a JSON with `qrCodePath` or base64 QR code
2. **OR** open in browser: `http://localhost:8080/qr/local-instance`
3. Scan the QR code with WhatsApp → "Connect device"
4. Wait for status to change to `"open"`

```bash
# Poll until WhatsApp is ready
while true; do
  status=$(curl -s http://localhost:8080/instance/connectionState/local-instance)
  echo "$status"
  if echo "$status" | grep -q '"open"'; then
    echo "✅ WhatsApp ready!"
    break
  fi
  sleep 2
done
```

## Local Agent Bridge (Test Without Railway)

```bash
# In another terminal
cd flagsmith-hackathon

# Create .env.local
cat > .env.local << 'EOF'
FLAGSMITH_URL=http://localhost:8000/api/v1
FLAGSMITH_ENV_KEY=cBNBAA6zVTVqMdbnnddoK7
FLAGSMITH_ADMIN_TOKEN=zX3bTReE.heimgC1WkwY8zXab3p8QfrN4xfxZ3CCF
FLAGSMITH_PROJECT_ID=1
TENANT=Orc Chefs
APPROVER=Jeffrey

EVOLUTION_API_URL=http://localhost:8080
EVOLUTION_API_KEY=
EVOLUTION_INSTANCE_NAME=local-instance

OPENROUTER_API_KEY=sk-or-...
OPENROUTER_MODEL=openai/gpt-4o-mini
PORT=8080
EOF

# Run the agent bridge
python whatsapp_agent.py
```

## Evolution API Endpoints You'll Use

| Endpoint | Purpose |
|----------|---------|
| `POST /instance/create` | Create WhatsApp instance |
| `GET /instance/connectionState/{name}` | Check status + QR code |
| `POST /message/sendText/{name}` | Send text reply |
| `POST /message/sendButtons/{name}` | Send button message |
| `PUT /chat/markMessageAsRead/{name}` | Mark read |
| `POST /webhook/set/{name}` | Configure webhook |
| `GET /chat/findOrCreatePairingCode/{name}` | Pairing code (alternative to QR) |

## Webhook Configuration (local)

```bash
# Set webhook URL (use ngrok for public HTTPS)
NGROK_URL=$(ngrok http 8080 --log=stdout | grep -o 'https://[^"]' | head -1)

curl -X POST http://localhost:8080/webhook/set/local-instance \
  -H "apikey: " \
  -H "Content-Type: application/json" \
  -d '{
    "url": "'"$NGROK_URL"'/webhook/evolution",
    "webhook_by_events": false,
    "webhook_base64": false,
    "events": ["MESSAGES_UPSERT"]
  }'
```

## Testing with Simulated Inbound

```bash
# In another terminal, send a test message
curl -X POST http://localhost:8080/message/sendText/local-instance \
  -H "apikey: " \
  -H "Content-Type: application/json" \
  -d '{"number": "5511999999999", "text": "Hi! I\'d like a burger."}'

# Or send via webhook sim (POST to your agent bridge)
curl -X POST http://localhost:8000/webhook/test \
  -H "Content-Type: application/json" \
  -d '{"phone": "5511999999999", "message": "Hi! I\'d like a burger."}'
```

## Troubleshooting

| Issue | Fix |
|-------|-----|
| QR code not showing | Wait 10-15s after `instance/create`, refresh `/connectionState` |
| "Integration WHATSAPP-BAILEYS not supported" | Use exact string `WHATSAPP-BAILEYS` (case-sensitive) |
| Connection stays `pending` | Check WhatsApp internet access, restart container |
| Agent can't send replies | Verify `EVOLUTION_API_URL` and `EVOLUTION_API_KEY` in .env |
| FastAPI CORS errors | Add `allow_origins` to FastAPI config if needed |
| Memory error in Docker | Add `--restart unless-stopped` and increase Docker memory |

## Development Tips

1. **Use ngrok** for public webhook during local dev:
   ```bash
   ngrok http 8080
   # Copy the https URL and set it in Evolution webhook config
   ```

2. **Keep Evolution running** between demo takes:
   ```bash
   docker restart evolution-api
   # Then re-pair WhatsApp QR if needed
   ```

3. **Clear events** between runs:
   ```bash
   rm flagsmith-hackathon/events.jsonl
   # Then reset flag to v1_good
   python -c "from common import patch_feature_state; patch_feature_state('agent.prompt.version', value='v1_good')"
   ```

4. **Test flags live**:
   - Flip `agent.prompt.version` to `v2_regression` in Flagsmith dashboard
   - Restart agent: `kill $(pgrep -f whatsapp_agent.py); python whatsapp_agent.py`
   - See behavior change immediately on new WhatsApp messages

## Comparison: n8n vs Python Bridge

| Aspect | n8n + Evolution | Python Bridge (this) |
|--------|----------------|---------------------|
| Latency | Higher (workflow serialization) | Lower (direct HTTP + asyncio) |
| Control | Visual drag-and-drop | Full code control |
| Flagsmith integration | Via n8n nodes | Via shared `common.py` |
| OpenRouter/LLM | Via n8n HTTP request node | Via `openrouter_client.py` |
| Deployment | Railway template | Dockerfile + Railway CLI |
| Learning curve | Low (visual) | Medium (Python async) |
| Custom routing | n8n IF/ELSE nodes | `llm_agent.py` routing logic |

**Recommendation**: Use the Python bridge for this hackathon demo — it gives you full control over the human approval gate, incident notes, and Flagsmith versioning that the judges will specifically check for. n8n is better for production workflow orchestration after the demo.

## Cleanup

```bash
# Stop Evolution Docker
docker compose down  # or: docker stop evolution-api; docker rm evolution-api

# Remove local data (optional)
rm -rf evolution-data

# Stop agent bridge
pkill -f whatsapp_agent.py
```