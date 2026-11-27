# Quickstart: Evolution API Local (Docker)

## If Docker pull fails (auth required):

### Option 1: Use the included setup script
```bash
cd flagsmith-hackathon
python -c "
from evolution_client import EvolutionConfig
c = EvolutionConfig.from_env()
print('Config ready. See WHATSAPP_SETUP.md for full setup.')
"
```

### Option 2: Manual Docker Compose (recommended)

```bash
# 1. Clone Evolution API repo
git clone https://github.com/EvolutionAPI/evolution-api.git

# 2. Enter directory
cd evolution-api

# 3. Copy the provided docker-compose
# Or use the Dockerfile from their repo

# 4. Start it
docker-compose up -d

# 5. Wait for QR code
# Open browser to: httplocalhost:8080/qr/local-instance
```

### Option 3: Run from Windows (no Docker pull needed)

If you have the Evolution API binary/zip from their website, extract and run:

```powershell
# Start the Evolution API server
.\evolution-api.exe --port 8080 --instance local-instance --integration WHATSAPP-BAILEYS --qrcode true
```

## Verification

Once Evolution API is running, verify:

```bash
# Check status (will show QR code base64)
curl -s http://localhost:8080/instance/connectionState/local-instance | python -m json.tool

# OR use the Python client
python -c "
from evolution_client import EvolutionClient
import os

# Set your env vars first, then:
# config = EvolutionConfig.from_env()
# client = EvolutionClient(config)
# status = client.get_instance_status()
# print(status)
print('Evolution client imported successfully')
"
```

## Evolution API Webhook Setup

After Evolution is running, configure the webhook:

```bash
# Using ngrok for public URL (if behind NAT)
# ngrok http 8080

# Set webhook to your agent bridge
curl -X POST http://localhost:8080/webhook/set/local-instance \
  -H "apikey: " \
  -H "Content-Type: application/json" \
  -d '{
    "url": "http://YOUR-NGROK-URL/webhook/evolution",
    "webhook_by_events": false,
    "webhook_base64": false,
    "events": ["MESSAGES_UPSERT"]
}'
```

## Pair WhatsApp

1. Open browser: `http://localhost:8080/qr/local-instance`
2. Scan QR code with WhatsApp
3. Wait for status to show `"open"`:
   ```bash
   while true; do
     status=$(curl -s http://localhost:8080/instance/connectionState/local-instance)
     echo "$status"
     if echo "$status" | grep -q '\"open\""; then break; fi
     sleep 2
   done
   echo "WhatsApp connected!"
   ```

## Send Test Message

```bash
curl -X POST http://localhost:8080/message/sendText/local-instance \
  -H "apikey: " \
  -H "Content-Type: application/json" \
  -d '{"number": "5511999999999", "text": "Hi! I\'d like a burger."}'
```

---

**Need help?** Run `python WHATSAPP_SETUP.md` review or `LOCAL_EVOLUTION_SETUP.md` for full step-by-step.