from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.database.postgres import get_db
from app.models.commodity import Commodity
from app.models.mandi_market import MandiMarket
from app.models.market_price import MarketPrice
from app.schemas.market_price import MarketPriceCreate, MarketPriceResponse
from app.core.dependencies import require_roles


router = APIRouter(
    prefix="/market-prices",
    tags=["Mandi Market - Prices"],
)


@router.post(
    "",
    response_model=MarketPriceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_market_price(
    payload: MarketPriceCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_roles("admin", "officer")),
):
    # Validate price ordering
    if not (
        payload.min_price <= payload.modal_price <= payload.max_price
    ):
        raise HTTPException(
            status_code=422,
            detail="Prices must satisfy min_price <= modal_price <= max_price.",
        )

    # Validate commodity
    commodity_result = await db.execute(
        select(Commodity).where(
            Commodity.id == payload.commodity_id,
            Commodity.is_active.is_(True),
        )
    )
    commodity = commodity_result.scalar_one_or_none()

    if commodity is None:
        raise HTTPException(
            status_code=404,
            detail="Active commodity not found.",
        )

    # Validate mandi
    market_result = await db.execute(
        select(MandiMarket).where(
            MandiMarket.id == payload.market_id,
            MandiMarket.is_active.is_(True),
        )
    )
    market = market_result.scalar_one_or_none()

    if market is None:
        raise HTTPException(
            status_code=404,
            detail="Active mandi market not found.",
        )

    # Prevent duplicate price for commodity, mandi and date
    existing_result = await db.execute(
        select(MarketPrice).where(
            MarketPrice.commodity_id == payload.commodity_id,
            MarketPrice.market_id == payload.market_id,
            MarketPrice.price_date == payload.price_date,
        )
    )

    if existing_result.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail="A price record already exists for this commodity, mandi and date.",
        )

    price_record = MarketPrice(
        commodity_id=payload.commodity_id,
        market_id=payload.market_id,
        price_date=payload.price_date,
        min_price=payload.min_price,
        modal_price=payload.modal_price,
        max_price=payload.max_price,
        price_unit=payload.price_unit.strip(),
        source=payload.source.strip(),
    )

    db.add(price_record)

    try:
        await db.commit()
        await db.refresh(price_record)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Duplicate market price record.",
        )

    return price_record


@router.get(
    "",
    response_model=list[MarketPriceResponse],
)
async def list_market_prices(
    commodity_id: int | None = Query(default=None, gt=0),
    market_id: int | None = Query(default=None, gt=0),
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

    query = select(MarketPrice)

    if commodity_id is not None:
        query = query.where(MarketPrice.commodity_id == commodity_id)

    if market_id is not None:
        query = query.where(MarketPrice.market_id == market_id)

    if start_date:
        query = query.where(MarketPrice.price_date >= start_date)

    if end_date:
        query = query.where(MarketPrice.price_date <= end_date)

    if state or district:
        query = query.join(
            MandiMarket,
            MarketPrice.market_id == MandiMarket.id,
        )

        if state:
            query = query.where(
                MandiMarket.state.ilike(f"%{state.strip()}%")
            )

        if district:
            query = query.where(
                MandiMarket.district.ilike(f"%{district.strip()}%")
            )

    query = query.order_by(MarketPrice.price_date.desc())

    result = await db.execute(query)

    return result.scalars().all()


@router.get(
    "/{price_id}",
    response_model=MarketPriceResponse,
)
async def get_market_price(
    price_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MarketPrice).where(MarketPrice.id == price_id)
    )

    price_record = result.scalar_one_or_none()

    if price_record is None:
        raise HTTPException(
            status_code=404,
            detail="Market price record not found.",
        )

    return price_record
