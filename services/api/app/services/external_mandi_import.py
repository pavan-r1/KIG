from datetime import date
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.commodity import Commodity
from app.models.mandi_market import MandiMarket
from app.models.market_price import MarketPrice

API_URL = "https://mandi-api.onrender.com/v1/prices"

SOURCE_NAME = "community_mandi_api"

def normalize(value: str) -> str:
    return value.strip().casefold()

def parse_price_date(value: Any) -> date | None:
    if not value:
        return None

    try:
        return date.fromisoformat(str(value).strip())
    except (ValueError, TypeError):
        return None

async def fetch_external_prices(
    state: str,
    commodity: str,
) -> list[dict]:
    params = {
        "state": state,
        "commodity": commodity,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(API_URL, params=params)
        response.raise_for_status()

        payload = response.json()

    if not isinstance(payload, dict):
        return []

    records = payload.get("data", [])

    if not isinstance(records, list):
        return []

    return [
        record
        for record in records
        if isinstance(record, dict)
    ]

async def import_mandi_prices(
    db: AsyncSession,
    state: str,
    commodity_name: str,
) -> dict:

    records = await fetch_external_prices(
        state=state,
        commodity=commodity_name,
    )

    summary = {
        "fetched": len(records),
        "imported": 0,
        "duplicates": 0,
        "invalid_records": 0,
        "unmatched_commodities": 0,
        "unmatched_markets": 0,
    }

    if not records:
        return summary

    commodity_result = await db.execute(
        select(Commodity).where(
            Commodity.name.ilike(commodity_name.strip()),
            Commodity.is_active.is_(True),
        )
    )

    commodity_obj = commodity_result.scalar_one_or_none()

    if commodity_obj is None:
        summary["unmatched_commodities"] = len(records)
        return summary

    try:
        for record in records:

            try:
                external_commodity = str(
                    record.get("commodity", "")
                ).strip()

                external_state = str(
                    record.get("state", "")
                ).strip()

                external_district = str(
                    record.get("district", "")
                ).strip()

                external_market = str(
                    record.get("market", "")
                ).strip()

                price_date = parse_price_date(
                    record.get("arrival_date")
                )

                min_price = float(record["min_price"])
                modal_price = float(record["modal_price"])
                max_price = float(record["max_price"])

            except (KeyError, ValueError, TypeError):
                summary["invalid_records"] += 1
                continue

            # Validate basic record fields
            if not all(
                [
                    external_commodity,
                    external_state,
                    external_district,
                    external_market,
                    price_date,
                ]
            ):
                summary["invalid_records"] += 1
                continue

            # Ensure API record matches the requested commodity/state
            if normalize(external_commodity) != normalize(
                commodity_obj.name
            ):
                summary["invalid_records"] += 1
                continue

            if normalize(external_state) != normalize(state):
                summary["invalid_records"] += 1
                continue

            # Validate price values
            if not (
                0 <= min_price <= modal_price <= max_price
            ):
                summary["invalid_records"] += 1
                continue

            if max_price <= 0:
                summary["invalid_records"] += 1
                continue

            # Match existing mandi market
            market_result = await db.execute(
                select(MandiMarket).where(
                    MandiMarket.name.ilike(
                        external_market
                    ),
                    MandiMarket.district.ilike(
                        external_district
                    ),
                    MandiMarket.state.ilike(
                        external_state
                    ),
                    MandiMarket.is_active.is_(True),
                )
            )

            market_obj = market_result.scalar_one_or_none()

            if market_obj is None:
                summary["unmatched_markets"] += 1
                continue

            # Prevent duplicate daily prices
            existing_result = await db.execute(
                select(MarketPrice).where(
                    MarketPrice.commodity_id
                    == commodity_obj.id,
                    MarketPrice.market_id
                    == market_obj.id,
                    MarketPrice.price_date
                    == price_date,
                )
            )

            existing_price = (
                existing_result.scalar_one_or_none()
            )

            if existing_price is not None:
                summary["duplicates"] += 1
                continue

            price_record = MarketPrice(
                commodity_id=commodity_obj.id,
                market_id=market_obj.id,
                price_date=price_date,
                min_price=min_price,
                modal_price=modal_price,
                max_price=max_price,
                price_unit=commodity_obj.unit,
                source=SOURCE_NAME,
            )

            db.add(price_record)

            summary["imported"] += 1

        await db.commit()

    except Exception:
        await db.rollback()
        raise

    return summary
