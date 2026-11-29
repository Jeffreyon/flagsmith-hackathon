#!/bin/bash
cd /mnt/c/Users/ELITEBOOK/Desktop/projects/flagsmith-hackathon
export PORT=9000
nohup python3 whatsapp_agent.py > /tmp/bridge.log 2>&1 </dev/null &
echo "started"