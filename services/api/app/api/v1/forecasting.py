from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.postgres import get_db
from app.models.market_price import MarketPrice
from app.schemas.forecasting import ForecastDatasetResponse

router = APIRouter(
    prefix="/forecasting",
    tags=["Mandi Price Forecasting"]
)


@router.get("/dataset", response_model=ForecastDatasetResponse)
async def prepare_forecasting_dataset(
    commodity_id: int = Query(..., gt=0),
    market_id: int = Query(..., gt=0),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    query = select(MarketPrice).where(
        MarketPrice.commodity_id == commodity_id,
        MarketPrice.market_id == market_id,
    )

    if start_date:
        query = query.where(MarketPrice.price_date >= start_date)

    if end_date:
        query = query.where(MarketPrice.price_date <= end_date)

    query = query.order_by(MarketPrice.price_date.asc())

    result = await db.execute(query)
    records = result.scalars().all()

    if not records:
        raise HTTPException(
            status_code=404,
            detail="No historical price records found for this commodity and mandi."
        )

    prices = [float(record.modal_price) for record in records]

    dataset = []

    for i in range(7, len(records)):
        current_record = records[i]

        previous_7 = prices[i - 7:i]
        lag_1 = prices[i - 1]
        lag_7 = prices[i - 7]
        rolling_mean_7 = sum(previous_7) / len(previous_7)

        dataset.append({
            "price_date": current_record.price_date,
            "modal_price": prices[i],
            "day_of_week": current_record.price_date.weekday(),
            "month": current_record.price_date.month,
            "lag_1": lag_1,
            "lag_7": lag_7,
            "rolling_mean_7": round(rolling_mean_7, 2),
        })

    sufficient_data = len(dataset) >= 30

    if sufficient_data:
        message = "Dataset prepared. It contains a usable number of feature rows for initial model experimentation."
    elif dataset:
        message = "Dataset prepared, but it is limited. More historical records are recommended before model training."
    else:
        message = "Historical records exist, but at least 8 price records are required to generate lag-based features."

    return ForecastDatasetResponse(
        commodity_id=commodity_id,
        market_id=market_id,
        total_records=len(records),
        usable_records=len(dataset),
        sufficient_data=sufficient_data,
        message=message,
        dataset=dataset,
    )
