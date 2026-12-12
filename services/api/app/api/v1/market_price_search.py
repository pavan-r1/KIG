from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import APIRouter, Depends, HTTPException, Query

from app.database.postgres import get_db
from app.models.commodity import Commodity
from app.models.mandi_market import MandiMarket
from app.models.market_price import MarketPrice
from app.schemas.farmer_market_price import FarmerMarketPriceResponse


router = APIRouter(
    prefix="/market-price-search",
    tags=["Mandi Market - Farmer Search"],
)


@router.get(
    "",
    response_model=list[FarmerMarketPriceResponse],
)
async def search_market_prices(
    commodity: str | None = Query(default=None, max_length=100),
    commodity_id: int | None = Query(default=None, gt=0),
    state: str | None = Query(default=None, max_length=100),
    district: str | None = Query(default=None, max_length=100),
    market_id: int | None = Query(default=None, gt=0),
    start_date: date | None = None,
    end_date: date | None = None,
    db: AsyncSession = Depends(get_db),
):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=422,
            detail="start_date cannot be later than end_date.",
        )

    query = (
        select(
            MarketPrice.commodity_id,
            Commodity.name.label("commodity_name"),
            Commodity.category.label("commodity_category"),
            MarketPrice.market_id,
            MandiMarket.name.label("market_name"),
            MandiMarket.state,
            MandiMarket.district,
            MandiMarket.village_or_city,
            MarketPrice.price_date,
            MarketPrice.min_price,
            MarketPrice.modal_price,
            MarketPrice.max_price,
            MarketPrice.price_unit,
            MarketPrice.source,
        )
        .join(Commodity, MarketPrice.commodity_id == Commodity.id)
        .join(MandiMarket, MarketPrice.market_id == MandiMarket.id)
        .where(
            Commodity.is_active.is_(True),
            MandiMarket.is_active.is_(True),
        )
    )

    if commodity:
        query = query.where(Commodity.name.ilike(f"%{commodity.strip()}%"))

    if commodity_id is not None:
        query = query.where(MarketPrice.commodity_id == commodity_id)

    if state:
        query = query.where(MandiMarket.state.ilike(f"%{state.strip()}%"))

    if district:
        query = query.where(
            MandiMarket.district.ilike(f"%{district.strip()}%")
        )

    if market_id is not None:
        query = query.where(MarketPrice.market_id == market_id)

    if start_date:
        query = query.where(MarketPrice.price_date >= start_date)

    if end_date:
        query = query.where(MarketPrice.price_date <= end_date)

    query = query.order_by(
        MarketPrice.price_date.desc(),
        Commodity.name.asc(),
        MandiMarket.name.asc(),
    )

    result = await db.execute(query)

    records = result.mappings().all()

    return [dict(record) for record in records]
