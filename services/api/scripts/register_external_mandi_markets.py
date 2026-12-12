import asyncio
import httpx

from sqlalchemy import select

import app.database.postgres as postgres
from app.models.mandi_market import MandiMarket


API_URL = "https://mandi-api.onrender.com/v1/prices"


def normalize(value):
    return str(value or "").strip().casefold()


async def main():
    print("Fetching external mandi market data...")

    response = httpx.get(
        API_URL,
        params={"state": "Karnataka", "commodity": "Tomato"},
        timeout=30,
    )
    response.raise_for_status()

    records = response.json().get("data", [])

    unique_markets = {}

    for record in records:
        name = str(record.get("market", "")).strip()
        district = str(record.get("district", "")).strip()
        state = str(record.get("state", "")).strip()

        if not name or not district or not state:
            continue

        key = (
            normalize(name),
            normalize(district),
            normalize(state),
        )

        unique_markets[key] = {
            "name": name,
            "district": district,
            "state": state,
        }

    print(f"External records fetched: {len(records)}")
    print(f"Unique markets found: {len(unique_markets)}")

    postgres.initialize_database()

    inserted = 0
    existing = 0

    try:
        async with postgres.SessionLocal() as db:

            result = await db.execute(select(MandiMarket))
            existing_markets = result.scalars().all()

            existing_keys = {
                (
                    normalize(m.name),
                    normalize(m.district),
                    normalize(m.state),
                )
                for m in existing_markets
            }

            for key, market in unique_markets.items():

                if key in existing_keys:
                    existing += 1
                    print(
                        f"SKIPPED: {market['name']} "
                        f"| {market['district']}"
                    )
                    continue

                new_market = MandiMarket(
                    name=market["name"],
                    market_code=None,
                    state=market["state"],
                    district=market["district"],
                    village_or_city=None,
                    is_active=True,
                )

                db.add(new_market)
                existing_keys.add(key)
                inserted += 1

                print(
                    f"ADDED: {market['name']} "
                    f"| {market['district']}"
                )

            await db.commit()

        print("\n========== IMPORT SUMMARY ==========")
        print(f"Unique markets: {len(unique_markets)}")
        print(f"Inserted: {inserted}")
        print(f"Already existing: {existing}")
        print("===================================")

    finally:
        await postgres.close_database()


if __name__ == "__main__":
    asyncio.run(main())
