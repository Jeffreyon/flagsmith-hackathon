#!/usr/bin/env python3
# Test WhatsApp bridge flow with v1_good flag
import requests, json, subprocess

# Reset flag to v1_good
subprocess.run(['python3', '-c', 'from common import patch_feature_state; patch_feature_state("agent.prompt.version", "v1_good")'])

phone = '234905000003'

# Step 1: Order burger  
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'I would like a burger'}, timeout=30)
reply1 = r.json()['reply']
print(f'v1_good Step 1 - I would like a burger')
print(f'  Reply: {reply1}')
print()

# Step 2: Pick size  
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'Big Bite'}, timeout=30)
reply2 = r.json()['reply']
print(f'v1_good Step 2 - Big Bite')
print(f'  Reply: {reply2}')
print()

# Step 3: Confirm
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'yes'}, timeout=30)
reply3 = r.json()['reply']
print(f'v1_good Step 3 - yes')
print(f'  Reply: {reply3}')
print()

print('v1_good flow: TEST COMPLETE')