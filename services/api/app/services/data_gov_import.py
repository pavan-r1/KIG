from datetime import date, datetime
from math import isfinite
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.commodity import Commodity
from app.models.mandi_market import MandiMarket
from app.models.market_price import MarketPrice
from app.services.data_gov_client import fetch_all_records


SOURCE_NAME = "data_gov_in"


def normalize(value: str) -> str:
    return value.strip().casefold()


def parse_price_date(value: Any) -> date | None:
    if not value:
        return None

    value = str(value).strip()

    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass

    return None


async def import_official_mandi_prices(
    db: AsyncSession,
    state: str,
    commodity_name: str,
) -> dict[str, Any]:

    api_result = await fetch_all_records(
        state=state,
        page_size=100,
        max_pages=20,
    )

    summary: dict[str, Any] = {
        "source": SOURCE_NAME,
        "success": api_result.get("success", False),
        "fetched": api_result.get("records_fetched", 0),
        "commodity_records_found": 0,
        "imported": 0,
        "duplicates": 0,
        "invalid_records": 0,
        "unmatched_commodities": 0,
        "unmatched_markets": 0,
        "error": api_result.get("error"),
    }

    if not api_result.get("success"):
        return summary

    # Apply commodity filtering locally.
    records = [
        record
        for record in api_result.get("records", [])
        if normalize(str(record.get("commodity", "")))
        == normalize(commodity_name)
    ]

    summary["commodity_records_found"] = len(records)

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

    market_result = await db.execute(
        select(MandiMarket).where(
            MandiMarket.state.ilike(state.strip()),
            MandiMarket.is_active.is_(True),
        )
    )

    markets = market_result.scalars().all()

    # Match markets by name and district within the requested state.
    market_lookup = {
        (
            normalize(market.name),
            normalize(market.district),
            normalize(market.state),
        ): market
        for market in markets
    }

    try:
        for record in records:
            try:
                record_state = str(record.get("state", "")).strip()
                record_district = str(
                    record.get("district", "")
                ).strip()
                record_market = str(
                    record.get("market", "")
                ).strip()
                record_commodity = str(
                    record.get("commodity", "")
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

            if not all(
                [
                    record_state,
                    record_district,
                    record_market,
                    record_commodity,
                    price_date,
                ]
            ):
                summary["invalid_records"] += 1
                continue

            if normalize(record_state) != normalize(state):
                summary["invalid_records"] += 1
                continue

            if normalize(record_commodity) != normalize(
                commodity_obj.name
            ):
                summary["invalid_records"] += 1
                continue

            if not all(
                isfinite(price)
                for price in (
                    min_price,
                    modal_price,
                    max_price,
                )
            ):
                summary["invalid_records"] += 1
                continue

            if not (
                0 < min_price <= modal_price <= max_price
            ):
                summary["invalid_records"] += 1
                continue

            market_obj = market_lookup.get(
                (
                    normalize(record_market),
                    normalize(record_district),
                    normalize(record_state),
                )
            )

            if market_obj is None:
                summary["unmatched_markets"] += 1
                continue

            existing_result = await db.execute(
                select(MarketPrice).where(
                    MarketPrice.commodity_id == commodity_obj.id,
                    MarketPrice.market_id == market_obj.id,
                    MarketPrice.price_date == price_date,
                )
            )

            if existing_result.scalar_one_or_none() is not None:
                summary["duplicates"] += 1
                continue

            db.add(
                MarketPrice(
                    commodity_id=commodity_obj.id,
                    market_id=market_obj.id,
                    price_date=price_date,
                    min_price=min_price,
                    modal_price=modal_price,
                    max_price=max_price,
                    price_unit=commodity_obj.unit,
                    source=SOURCE_NAME,
                )
            )

            summary["imported"] += 1

        await db.commit()

    except Exception:
        await db.rollback()
        raise

    return summary
