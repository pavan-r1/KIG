import asyncio
import os
import httpx

URL = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"

async def main():
    base = {
        "api-key": os.environ["DATA_GOV_API_KEY"],
        "format": "json",
        "limit": 5,
    }

    tests = [
        ("lowercase state", {"filters[state]": "Karnataka"}),
        ("uppercase State", {"filters[State]": "Karnataka"}),
        ("lowercase commodity", {"filters[commodity]": "Tomato"}),
        ("uppercase Commodity", {"filters[Commodity]": "Tomato"}),
    ]

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(60, connect=15),
        headers={"User-Agent": "Mozilla/5.0"},
        http2=False,
    ) as client:
        for name, filters in tests:
            params = {**base, **filters}
            response = await client.get(URL, params=params)
            response.raise_for_status()
            data = response.json()
            records = data.get("records", [])
            print("\nTEST:", name)
            print("TOTAL:", data.get("total"))
            print("RECORDS:", len(records))
            for record in records[:2]:
                print(record)

asyncio.run(main())
