import requests, json

# Test with fresh phone - new agent session
phone = '234905000005'

print('=== Testing fresh WhatsApp agent session ===')
print()

# Step 1: Menu
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'menu'}, timeout=30)
reply = r.json()['reply']
print(f'1. "menu": {reply}')

# Step 2: Order burger
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'I would like a burger'}, timeout=30)
reply = r.json()['reply']
print(f'2. "I would like a burger": {reply}')

# Step 3: Pick size (v1_good asks size)
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'Big Bite'}, timeout=30)
reply = r.json()['reply']
print(f'3. "Big Bite": {reply}')

# Step 4: Confirm
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'yes'}, timeout=30)
reply = r.json()['reply']
print(f'4. "yes": {reply}')
print()

print('=== Test complete ===')