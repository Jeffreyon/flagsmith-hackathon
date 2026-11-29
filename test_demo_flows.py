import requests, json, subprocess

# Ensure flag is v1_good
subprocess.run(['python3', '-c', 'from common import patch_feature_state; patch_feature_state("agent.prompt.version", value="v1_good")'])

phone = '234905000001'

print('=== v1_good FLOW (asks which size) ===')
print()

# Step 1: Ask for burger
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'I would like a burger'}, timeout=30)
reply1 = r.json()['reply']
print(f'1. "I would like a burger"')
print(f'   Reply: {reply1}')
print()

# Step 2: Ask for parfait
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'I would like a parfait'}, timeout=30)
reply2 = r.json()['reply']
print(f'2. "I would like a parfait"')
print(f'   Reply: {reply2}')
print()

# Step 3: Pick size for burger
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'Big Bite'}, timeout=30)
reply3 = r.json()['reply']
print(f'3. "Big Bite"')
print(f'   Reply: {reply3}')
print()

# Step 4: Confirm
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'yes'}, timeout=30)
reply4 = r.json()['reply']
print(f'4. "yes"')
print(f'   Reply: {reply4}')
print()

print('=== v2_regression FLOW (skips size) ===')
print()

# Switch to v2_regression
subprocess.run(['python3', '-c', 'from common import patch_feature_state; patch_feature_state("agent.prompt.version", value="v2_regression")'])

phone2 = '234905000002'

# Step 1: Ask for burger (v2 should skip size, go straight to summary)
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone2,'message':'I would like a burger'}, timeout=30)
reply5 = r.json()['reply']
print(f'1. v2_regression - "I would like a burger"')
print(f'   Reply: {reply5}')
print()

# Step 2: Confirm (since v2 already produced summary)
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone2,'message':'yes'}, timeout=30)
reply6 = r.json()['reply']
print(f'2. v2_regression - "yes"')
print(f'   Reply: {reply6}')
print()

print('=== TESTS COMPLETE ===')