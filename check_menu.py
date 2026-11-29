from common import load_menu
menu = load_menu()
for item in menu[:3]:
    print(f'Item: {item}')
    print(f'  Keys: {list(item.keys())}')
    print(f'  sku: {item.get("sku", "N/A")}')