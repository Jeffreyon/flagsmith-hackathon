from common import load_menu

menu = load_menu()
print('Menu items:')
for item in menu:
    print(f'  {item["name"]}')
print()

# Test _sku_for logic
text = 'i would like a parfait'
normalised = ' '.join(text.lower().strip().split())
print(f'Normalised message: "{normalised}"')
for item in menu:
    if item['name'].lower() in normalised:
        print(f'  MATCH: {item["name"]}')
    else:
        print(f'  NO MATCH: {item["name"]}')