#!/bin/bash
cd /mnt/c/Users/ELITEBOOK/Desktop/projects/flagsmith
docker-compose up -d
echo "EXIT_CODE=$?"
docker ps --format "{{.Names}} {{.Status}}"