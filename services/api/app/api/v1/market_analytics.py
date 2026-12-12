from datetime import date

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import APIRouter, Depends, HTTPException, Query

from app.database.postgres import get_db
from app.models.market_price import MarketPrice
from app.models.commodity import Commodity
from app.models.mandi_market import MandiMarket

from app.schemas.market_analytics import (
    MarketPriceHistoryItem,
    MarketPriceSummary,
    MandiPriceComparisonItem,
)


router = APIRouter(
    prefix="/market-analytics",
    tags=["Mandi Market - Analytics"],
)


# --------------------------------------------------
# 1. PRICE HISTORY
# --------------------------------------------------

@router.get(
    "/history",
    response_model=list[MarketPriceHistoryItem],
)
async def get_price_history(
    commodity_id: int = Query(gt=0),
    market_id: int = Query(gt=0),
    start_date: date | None = None,
    end_date: date | None = None,
    db: AsyncSession = Depends(get_db),
):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=422,
            detail="start_date cannot be later than end_date.",
        )

    query = select(
        MarketPrice.price_date,
        MarketPrice.min_price,
        MarketPrice.modal_price,
        MarketPrice.max_price,
        MarketPrice.price_unit,
    ).where(
        MarketPrice.commodity_id == commodity_id,
        MarketPrice.market_id == market_id,
    )

    if start_date:
        query = query.where(MarketPrice.price_date >= start_date)

    if end_date:
        query = query.where(MarketPrice.price_date <= end_date)

    query = query.order_by(MarketPrice.price_date.asc())

    result = await db.execute(query)

    return [dict(row) for row in result.mappings().all()]


# --------------------------------------------------
# 2. PRICE SUMMARY
# --------------------------------------------------

@router.get(
    "/summary",
    response_model=MarketPriceSummary,
)
async def get_price_summary(
    commodity_id: int = Query(gt=0),
    market_id: int = Query(gt=0),
    start_date: date | None = None,
    end_date: date | None = None,
    db: AsyncSession = Depends(get_db),
):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=422,
            detail="start_date cannot be later than end_date.",
        )

    query = select(
        MarketPrice.commodity_id,
        MarketPrice.market_id,
        func.count(MarketPrice.id).label("records_count"),
        func.avg(MarketPrice.modal_price).label("average_modal_price"),
        func.min(MarketPrice.min_price).label("lowest_recorded_min_price"),
        func.max(MarketPrice.max_price).label("highest_recorded_max_price"),
        func.min(MarketPrice.price_unit).label("price_unit"),
    ).where(
        MarketPrice.commodity_id == commodity_id,
        MarketPrice.market_id == market_id,
    )

    if start_date:
        query = query.where(MarketPrice.price_date >= start_date)

    if end_date:
        query = query.where(MarketPrice.price_date <= end_date)

    query = query.group_by(
        MarketPrice.commodity_id,
        MarketPrice.market_id,
    )

    result = await db.execute(query)

    summary = result.mappings().one_or_none()

    if summary is None:
        raise HTTPException(
            status_code=404,
            detail="No price records found for the selected filters.",
        )

    return dict(summary)


# --------------------------------------------------
# 3. MANDI COMPARISON
# --------------------------------------------------

@router.get(
    "/compare",
    response_model=list[MandiPriceComparisonItem],
)
async def compare_mandi_prices(
    commodity_id: int = Query(gt=0),
    state: str | None = Query(default=None, max_length=100),
    district: str | None = Query(default=None, max_length=100),
    start_date: date | None = None,
    end_date: date | None = None,
    db: AsyncSession = Depends(get_db),
):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=422,
            detail="start_date cannot be later than end_date.",
        )

    query = select(
        MarketPrice.market_id,
        MandiMarket.name.label("market_name"),
        MandiMarket.state,
        MandiMarket.district,
        func.avg(MarketPrice.modal_price).label("average_modal_price"),
        func.count(MarketPrice.id).label("records_count"),
        func.min(MarketPrice.price_unit).label("price_unit"),
    ).join(
        MandiMarket,
        MarketPrice.market_id == MandiMarket.id,
    ).where(
        MarketPrice.commodity_id == commodity_id,
        MandiMarket.is_active.is_(True),
    )

    if state:
        query = query.where(
            MandiMarket.state.ilike(f"%{state.strip()}%")
        )

    if district:
        query = query.where(
            MandiMarket.district.ilike(f"%{district.strip()}%")
        )

    if start_date:
        query = query.where(MarketPrice.price_date >= start_date)

    if end_date:
        query = query.where(MarketPrice.price_date <= end_date)

    query = query.group_by(
        MarketPrice.market_id,
        MandiMarket.name,
        MandiMarket.state,
        MandiMarket.district,
    ).order_by(
        func.avg(MarketPrice.modal_price).desc()
    )

    result = await db.execute(query)

    return [dict(row) for row in result.mappings().all()]
