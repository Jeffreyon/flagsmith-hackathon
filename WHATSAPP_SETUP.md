# WhatsApp + OpenRouter Integration Setup

## Architecture

```
WhatsApp User → Evolution API (Railway) → Webhook → AGENT GUARD (Railway) → Flagsmith + OpenRouter
                    ↑                         ↓
              WhatsApp Cloud            Flagsmith controls
              API / Baileys             prompt version
                                         OpenRouter = LLM
```

## 1. Deploy Evolution API on Railway

### Option A: One-click template (recommended)
```bash
# Install Railway CLI
bash <(curl -fsSL https://railway.com/install.sh) --agents -y

# Login
railway login

# Deploy Evolution API from template
railway init --name evolution-api
railway add --service evolution --template evolution-api/evolution-api
# Or use the official template: https://github.com/EvolutionAPI/evolution-api
```

### Option B: Manual deploy
```bash
railway init --name evolution-api
railway up --dockerfile=Dockerfile.evolution
# Use Evolution's official Dockerfile from https://github.com/EvolutionAPI/evolution-api
```

### After deploy:
1. Get the service URL: `railway status --json` → copy `url`
2. Get API key: `railway variable get EVOLUTION_API_KEY` (or set one)
3. Create instance via API or dashboard

```bash
# Set API key if not auto-generated
railway variable set EVOLUTION_API_KEY=your-secure-key-here --service evolution

# Create WhatsApp instance
curl -X POST https://your-evolution-api.railway.app/instance/create \
  -H "apikey: your-secure-key-here" \
  -H "Content-Type: application/json" \
  -d '{"instanceName":"agent-guard","qrcode":true,"integration":"WHATSAPP-BAILEYS"}'

# Get QR code to pair WhatsApp
curl https://your-evolution-api.railway.app/instance/connectionState/agent-guard \
  -H "apikey: your-secure-key-here"
```

## 2. Get OpenRouter API Key

1. Go to https://openrouter.ai/keys
2. Create new key
3. Add credits (supports 100+ models)

## 3. Configure AGENT GUARD for Railway

```bash
# In your flagsmith-hackathon directory
railway init --name agent-guard
railway link --project <your-project-id>

# Set all required variables
railway variable set FLAGSMITH_URL=https://your-flagsmith.railway.app/api/v1
railway variable set FLAGSMITH_ENV_KEY=your_env_key
railway variable set FLAGSMITH_ADMIN_TOKEN=your_admin_token
railway variable set FLAGSMITH_PROJECT_ID=1
railway variable set TENANT="Orc Chefs"
railway variable set APPROVER="your_name"

railway variable set EVOLUTION_API_URL=https://your-evolution-api.railway.app
railway variable set EVOLUTION_API_KEY=your_evolution_api_key
railway variable set EVOLUTION_INSTANCE_NAME=agent-guard

railway variable set OPENROUTER_API_KEY=your_openrouter_key
railway variable set OPENROUTER_MODEL=openai/gpt-4o-mini

# Deploy
railway up
```

## 4. Connect Evolution Webhook to AGENT GUARD

After AGENT GUARD deploys, get its URL:

```bash
railway status --json  # Copy the service URL
```

Then configure Evolution API webhook:

```bash
curl -X POST https://your-evolution-api.railway.app/webhook/set/agent-guard \
  -H "apikey: your_evolution_api_key" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://your-agent-guard.railway.app/webhook/evolution",
    "webhook_by_events": false,
    "webhook_base64": false,
    "events": ["MESSAGES_UPSERT"]
  }'
```

## 5. Test the Full Flow

1. **Pair WhatsApp**: Scan QR code from Evolution API
2. **Send message** to the WhatsApp number
3. **Watch logs**: `railway logs --service agent-guard`
4. **Verify Flagsmith control**: Flip `agent.prompt.version` in Flagsmith dashboard, see behavior change

## Local Development

```bash
# Copy .env.example to .env and fill in values
cp .env.example .env

# Run locally (needs ngrok for webhook)
ngrok http 8080
# Update Evolution webhook URL to ngrok URL

python whatsapp_agent.py
```

## Key Files

| File | Purpose |
|------|---------|
| `evolution_client.py` | Evolution API HTTP client |
| `openrouter_client.py` | OpenRouter LLM client |
| `whatsapp_agent.py` | FastAPI webhook receiver + agent bridge |
| `llm_agent.py` | LLM-enhanced agent (NLU via OpenRouter) |
| `Dockerfile` | Railway container build |
| `railway.json` | Railway deploy config |

## Prompt Version Behavior (controlled by Flagsmith)

| Version | Behavior |
|---------|----------|
| `v1_good` | Asks for size before order summary (uses LLM to detect missing size) |
| `v2_regression` | Skips size question, guesses default SKU |

The LLM only handles **intent parsing** (NLU). The **behavioral difference** (ask vs guess) is 100% controlled by the Flagsmith flag — this is the core demo point.

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Webhook not receiving | Check Evolution API logs, verify webhook URL is public HTTPS |
| "Could not set variant trait" | Ensure Flagsmith env key is correct, instance exists |
| OpenRouter 401 | Verify API key, check credits at openrouter.ai |
| Agent replies "something went wrong" | Check railway logs for Python traceback |
| QR code not showing | Evolution instance may need restart: `railway restart --service evolution` |