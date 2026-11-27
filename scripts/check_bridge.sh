#!/usr/bin/env bash
# Verify the WhatsApp bridge imports cleanly inside WSL (no server started).
set -eu
cd /mnt/c/Users/ELITEBOOK/Desktop/projects/flagsmith-hackathon
python3 -c 'import whatsapp_agent; print("bridge import OK")'
