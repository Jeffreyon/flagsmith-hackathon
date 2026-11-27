#!/usr/bin/env bash
# Recreate the Evolution API stack with a clean database volume (fresh dev env).
set -eu
cd /mnt/c/Users/ELITEBOOK/Desktop/projects/evolution-api
docker-compose down -v
docker-compose up -d
sleep 5
docker ps --format "{{.Names}} {{.Status}}"
