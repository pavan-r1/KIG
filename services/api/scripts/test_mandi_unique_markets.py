import httpx

API_URL = "https://mandi-api.onrender.com/v1/prices"

params = {
    "state": "Karnataka",
    "commodity": "Tomato",
}

response = httpx.get(API_URL, params=params, timeout=30)
response.raise_for_status()

records = response.json().get("data", [])

markets = {}

for record in records:
    key = (
        record.get("market"),
        record.get("district"),
        record.get("state"),
    )

    markets[key] = markets.get(key, 0) + 1

print(f"\nTotal external records: {len(records)}")
print(f"Unique markets: {len(markets)}\n")

for (market, district, state), count in sorted(
    markets.items(),
    key=lambda x: (x[0][1] or "", x[0][0] or ""),
):
    print(
        f"{market} | {district} | {state} | "
        f"records: {count}"
    )
