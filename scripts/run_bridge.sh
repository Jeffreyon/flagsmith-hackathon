#!/usr/bin/env bash
# Run the WhatsApp bridge inside WSL so the Evolution API container can reach it.
# Evolution webhook target: http://host.docker.internal:9000/webhook/evolution
set -eu
cd /mnt/c/Users/ELITEBOOK/Desktop/projects/flagsmith-hackathon
export PORT="${PORT:-9000}"
exec python3 whatsapp_agent.py
