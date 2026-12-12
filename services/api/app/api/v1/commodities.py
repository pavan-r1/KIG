from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.database.postgres import get_db
from app.models.commodity import Commodity
from app.schemas.commodity import CommodityCreate, CommodityResponse
from app.core.dependencies import require_roles


router = APIRouter(
    prefix="/commodities",
    tags=["Mandi Market - Commodities"],
)


@router.post(
    "",
    response_model=CommodityResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_commodity(
    payload: CommodityCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_roles("admin")),
):
    normalized_name = payload.name.strip()

    if not normalized_name:
        raise HTTPException(
            status_code=422,
            detail="Commodity name cannot be empty.",
        )

    existing = await db.execute(
        select(Commodity).where(
            Commodity.name.ilike(normalized_name)
        )
    )

    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail="A commodity with this name already exists.",
        )

    commodity = Commodity(
        name=normalized_name,
        category=payload.category.strip() if payload.category else None,
        unit=payload.unit.strip(),
        is_active=True,
    )

    db.add(commodity)

    try:
        await db.commit()
        await db.refresh(commodity)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Commodity already exists.",
        )

    return commodity


@router.get(
    "",
    response_model=list[CommodityResponse],
)
async def list_commodities(
    search: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=100),
    active_only: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
):
    query = select(Commodity)

    if active_only:
        query = query.where(Commodity.is_active.is_(True))

    if search:
        query = query.where(Commodity.name.ilike(f"%{search.strip()}%"))

    if category:
        query = query.where(Commodity.category.ilike(f"%{category.strip()}%"))

    query = query.order_by(Commodity.name.asc())

    result = await db.execute(query)

    return result.scalars().all()


@router.get(
    "/{commodity_id}",
    response_model=CommodityResponse,
)
async def get_commodity(
    commodity_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Commodity).where(Commodity.id == commodity_id)
    )

    commodity = result.scalar_one_or_none()

    if commodity is None:
        raise HTTPException(
            status_code=404,
            detail="Commodity not found.",
        )

    return commodity
