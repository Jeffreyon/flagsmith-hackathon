import requests, json

# Fresh phone number - new agent session
phone = '234905000005'

print('=== Testing v1_good flow with fresh phone ===')
print()

# Step 1: Menu
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'menu'}, timeout=30)
reply = r.json()['reply']
print(f'1. "menu": {reply[:80]}...')

# Step 2: Order burger
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'I would like a burger'}, timeout=30)
reply = r.json()['reply']
print(f'2. "I would like a burger": {reply}')

# Step 3: Order parfait  
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'I would like a parfait'}, timeout=30)
reply = r.json()['reply']
print(f'3. "I would like a parfait": {reply}')

# Step 4: Pick size for burger (v1 should ask)
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'Big Bite'}, timeout=30)
reply = r.json()['reply']
print(f'4. "Big Bite": {reply}')

# Step 5: Confirm
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'yes'}, timeout=30)
reply = r.json()['reply']
print(f'5. "yes": {reply}')