#!/usr/bin/env bash
# Bring the Evolution API stack up, retrying pulls that hit CDN timeouts.
set -u
cd /mnt/c/Users/ELITEBOOK/Desktop/projects/evolution-api || exit 1
for i in $(seq 1 30); do
  echo "=== evolution attempt $i ==="
  if docker-compose up -d > /tmp/up_evolution.log; then
    echo "UP_OK attempt $i"
    break
  fi
  tail -2 /tmp/up_evolution.log
  sleep 4
done
docker ps --format "{{.Names}} {{.Status}}"
