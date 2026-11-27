import json, urllib.request

url = "https://deluchis.com.ng/api/menu/rest_demo_001"
with urllib.request.urlopen(url) as r:
    data = json.load(r)

items = []
for cat in data["categories"]:
    for it in cat["items"]:
        if not it.get("available", True):
            continue
        if it.get("sold_out"):
            continue
        items.append({
            "id": it["id"],
            "name": it["name"],
            "category": cat["name"],
            "description": it.get("description") or "",
            "price": it["price"],
            "available": it.get("available", True),
            "sold_out": it.get("sold_out", False),
            "prep_time_minutes": it.get("prep_time_minutes"),
            "image_url": ("https://deluchis.com.ng" + it["image_url"]) if it.get("image_url") else None,
            "popular": it.get("popular", False),
            "is_veg": it.get("is_veg", False),
            "is_spicy": it.get("is_spicy", False),
        })
        if len(items) >= 30:
            break
    if len(items) >= 30:
        break

with open("menu.json", "w") as f:
    json.dump(items, f, indent=2)
print("wrote", len(items))