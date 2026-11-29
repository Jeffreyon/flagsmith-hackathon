import requests, json

# Test with a completely fresh phone number
phone = '234905000001'

# Step 1: Just ask for menu
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'menu'}, timeout=30)
reply1 = r.json()['reply']
print(f'1. menu: {reply1[:80]}...')

# Step 2: Order burger  
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'I would like a burger'}, timeout=30)
reply2 = r.json()['reply']
print(f'2. I would like a burger: {reply2}')

# Step 3: Pick size
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'Big Bite'}, timeout=30)
reply3 = r.json()['reply']
print(f'3. Big Bite: {reply3}')

# Step 4: Confirm
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'yes'}, timeout=30)
reply4 = r.json()['reply']
print(f'4. yes: {reply4}')