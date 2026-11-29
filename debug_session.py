import requests, json

phone = '234905000002'

# Step 1: Check menu
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'menu'}, timeout=30)
reply = r.json()['reply']
print(f'Step 1 - menu: {reply}')

# Step 2: Order burger
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone,'message':'I would like a burger'}, timeout=30)
reply = r.json()['reply']
print(f'Step 2 - I would like a burger: {reply}')

# Step 2.5: Reset state by using new phone
phone2 = '234905000003'

# Step 2: Order burger (new phone)
r = requests.post('http://localhost:9000/webhook/test', json={'phone':phone2,'message':'I would like a burger'}, timeout=30)
reply = r.json()['reply']
print(f'Step 2 (new phone) - I would like a burger: {reply}')