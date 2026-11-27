#!/usr/bin/env bash
# Bring the Flagsmith stack up, retrying pulls that hit CDN timeouts.
set -u
cd /mnt/c/Users/ELITEBOOK/Desktop/projects/flagsmith || exit 1
for i in $(seq 1 30); do
  echo "=== flagsmith attempt $i ==="
  if docker-compose up -d > /tmp/up_flagsmith.log; then
    echo "UP_OK attempt $i"
    break
  fi
  tail -2 /tmp/up_flagsmith.log
  sleep 4
done
docker ps --format "{{.Names}} {{.Status}}"
