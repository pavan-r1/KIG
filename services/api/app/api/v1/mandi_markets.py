from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.database.postgres import get_db
from app.models.mandi_market import MandiMarket
from app.schemas.mandi_market import MandiMarketCreate, MandiMarketResponse
from app.core.dependencies import require_roles


router = APIRouter(
    prefix="/mandi-markets",
    tags=["Mandi Market - Markets"],
)


@router.post(
    "",
    response_model=MandiMarketResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_mandi_market(
    payload: MandiMarketCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_roles("admin")),
):
    normalized_name = payload.name.strip()
    normalized_state = payload.state.strip()
    normalized_district = payload.district.strip()

    if not normalized_name or not normalized_state or not normalized_district:
        raise HTTPException(
            status_code=422,
            detail="Market name, state and district cannot be empty.",
        )

    if payload.market_code:
        normalized_code = payload.market_code.strip()
        if not normalized_code:
            normalized_code = None
    else:
        normalized_code = None

    existing_name = await db.execute(
        select(MandiMarket).where(
            MandiMarket.name.ilike(normalized_name),
            MandiMarket.district.ilike(normalized_district),
            MandiMarket.state.ilike(normalized_state),
        )
    )

    if existing_name.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail="This mandi already exists in the same district and state.",
        )

    if normalized_code:
        existing_code = await db.execute(
            select(MandiMarket).where(
                MandiMarket.market_code == normalized_code
            )
        )

        if existing_code.scalar_one_or_none():
            raise HTTPException(
                status_code=409,
                detail="This market code is already in use.",
            )

    mandi = MandiMarket(
        name=normalized_name,
        market_code=normalized_code,
        state=normalized_state,
        district=normalized_district,
        village_or_city=(
            payload.village_or_city.strip()
            if payload.village_or_city and payload.village_or_city.strip()
            else None
        ),
        is_active=True,
    )

    db.add(mandi)

    try:
        await db.commit()
        await db.refresh(mandi)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Mandi market or market code already exists.",
        )

    return mandi


@router.get(
    "",
    response_model=list[MandiMarketResponse],
)
async def list_mandi_markets(
    search: str | None = Query(default=None, max_length=100),
    state: str | None = Query(default=None, max_length=100),
    district: str | None = Query(default=None, max_length=100),
    active_only: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
):
    query = select(MandiMarket)

    if active_only:
        query = query.where(MandiMarket.is_active.is_(True))

    if search:
        search_term = f"%{search.strip()}%"
        query = query.where(
            MandiMarket.name.ilike(search_term)
            | MandiMarket.district.ilike(search_term)
            | MandiMarket.state.ilike(search_term)
            | MandiMarket.village_or_city.ilike(search_term)
        )

    if state:
        query = query.where(MandiMarket.state.ilike(f"%{state.strip()}%"))

    if district:
        query = query.where(
            MandiMarket.district.ilike(f"%{district.strip()}%")
        )

    query = query.order_by(
        MandiMarket.state.asc(),
        MandiMarket.district.asc(),
        MandiMarket.name.asc(),
    )

    result = await db.execute(query)

    return result.scalars().all()


@router.get(
    "/{mandi_id}",
    response_model=MandiMarketResponse,
)
async def get_mandi_market(
    mandi_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MandiMarket).where(MandiMarket.id == mandi_id)
    )

    mandi = result.scalar_one_or_none()

    if mandi is None:
        raise HTTPException(
            status_code=404,
            detail="Mandi market not found.",
        )

    return mandi
