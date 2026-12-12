
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.database.postgres import get_db
from app.models.user import User
from app.models.farmer import FarmerProfile
from app.models.land import LandRecord
from app.models.land_document import LandDocument
from app.models.crop import CropRecord, CropSeason
from app.models.role import Role
from app.schemas.farmer import (
    FarmerProfileUpdate,
    FarmerProfileResponse,
    LandCreate,
    LandResponse,
    CropCreate,
    CropResponse,
)

router = APIRouter(prefix="/farmer", tags=["Farmer Management"])


@router.get("/officer/verification/pending")
async def list_farmer_verification_queue(
    db: AsyncSession = Depends(get_db),
    current_officer: User = Depends(require_roles("officer")),
):
    farmer_role_result = await db.execute(select(Role).where(Role.name == "farmer"))
    farmer_role = farmer_role_result.scalar_one_or_none()
    if farmer_role is None:
        raise HTTPException(status_code=500, detail="Farmer role is not configured.")
    result = await db.execute(
        select(User, FarmerProfile)
        .join(FarmerProfile, FarmerProfile.user_id == User.id)
        .where(User.role_id == farmer_role.id, User.is_verified.is_(False), User.is_active.is_(True))
        .order_by(User.created_at.asc())
    )
    rows = result.all()
    profiles_by_user = {user.id: profile for user, profile in rows}
    land_result = await db.execute(
        select(LandRecord).where(LandRecord.farmer_id.in_([profile.id for profile in profiles_by_user.values()]))
        if profiles_by_user else select(LandRecord).where(LandRecord.id == -1)
    )
    lands = land_result.scalars().all()
    land_ids = [land.id for land in lands]
    documents_result = await db.execute(
        select(LandDocument).where(LandDocument.land_id.in_(land_ids))
        if land_ids else select(LandDocument).where(LandDocument.id == -1)
    )
    documents_by_land: dict[int, list[LandDocument]] = {}
    for document in documents_result.scalars().all():
        documents_by_land.setdefault(document.land_id, []).append(document)
    lands_by_farmer: dict[int, list[LandRecord]] = {}
    for land in lands:
        lands_by_farmer.setdefault(land.farmer_id, []).append(land)

    return [
        {
            "id": user.id,
            "full_name": user.full_name,
            "phone_number": user.phone_number,
            "email": user.email,
            "created_at": user.created_at,
            "village": profile.village,
            "taluk": profile.taluk,
            "district": profile.district,
            "state": profile.state,
            "postal_code": profile.postal_code,
            "total_land_acres": profile.total_land_acres,
            "lands": [
                {
                    "id": land.id,
                    "survey_number": land.survey_number,
                    "village": land.village,
                    "taluk": land.taluk,
                    "district": land.district,
                    "state": land.state,
                    "area_acres": land.area_acres,
                    "documents": [
                        {"id": document.id, "document_type": document.document_type, "original_filename": document.original_filename}
                        for document in documents_by_land.get(land.id, [])
                    ],
                }
                for land in lands_by_farmer.get(profile.id, [])
            ],
        }
        for user, profile in result.all()
    ]


@router.get("/officer/verification/{farmer_user_id}/documents/{document_id}/download")
async def download_farmer_verification_document(
    farmer_user_id: int,
    document_id: int,
    db: AsyncSession = Depends(get_db),
    current_officer: User = Depends(require_roles("officer")),
):
    document_result = await db.execute(
        select(LandDocument)
        .join(LandRecord, LandRecord.id == LandDocument.land_id)
        .join(FarmerProfile, FarmerProfile.id == LandRecord.farmer_id)
        .where(LandDocument.id == document_id, FarmerProfile.user_id == farmer_user_id)
    )
    document = document_result.scalar_one_or_none()
    if document is None:
        raise HTTPException(status_code=404, detail="Farmer land document not found.")
    storage_root = (Path.cwd() / "storage" / "lands").resolve()
    file_path = (Path.cwd() / document.storage_key).resolve()
    if not file_path.is_relative_to(storage_root):
        raise HTTPException(status_code=403, detail="Invalid land document storage path.")
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Stored land document file not found.")
    return FileResponse(file_path, media_type=document.mime_type or "application/octet-stream", filename=document.original_filename)


@router.patch("/officer/verification/{farmer_user_id}/verify")
async def verify_farmer_account(
    farmer_user_id: int,
    db: AsyncSession = Depends(get_db),
    current_officer: User = Depends(require_roles("officer")),
):
    farmer_role_result = await db.execute(select(Role).where(Role.name == "farmer"))
    farmer_role = farmer_role_result.scalar_one_or_none()
    if farmer_role is None:
        raise HTTPException(status_code=500, detail="Farmer role is not configured.")
    result = await db.execute(
        select(User).where(User.id == farmer_user_id, User.role_id == farmer_role.id)
    )
    farmer_user = result.scalar_one_or_none()
    if farmer_user is None:
        raise HTTPException(status_code=404, detail="Farmer account not found.")
    if not farmer_user.is_active:
        raise HTTPException(status_code=409, detail="Inactive farmer account cannot be verified.")
    farmer_user.is_verified = True
    await db.commit()
    await db.refresh(farmer_user)
    return {"id": farmer_user.id, "is_verified": farmer_user.is_verified}


async def get_farmer_profile(db: AsyncSession, user_id: int):
    result = await db.execute(
        select(FarmerProfile).where(FarmerProfile.user_id == user_id)
    )
    profile = result.scalar_one_or_none()

    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="Farmer profile not found.",
        )

    return profile


@router.get("/profile", response_model=FarmerProfileResponse)
async def view_profile(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    return await get_farmer_profile(db, current_user.id)


@router.patch("/profile", response_model=FarmerProfileResponse)
async def update_profile(
    payload: FarmerProfileUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    profile = await get_farmer_profile(db, current_user.id)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)

    await db.commit()
    await db.refresh(profile)
    return profile



@router.post(
    "/lands",
    response_model=LandResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_land(
    payload: LandCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    profile = await get_farmer_profile(db, current_user.id)

    land = LandRecord(
        farmer_id=profile.id,
        **payload.model_dump(),
    )

    db.add(land)

    # Flush the new land record before calculating the total.
    await db.flush()

    total_result = await db.execute(
        select(func.coalesce(func.sum(LandRecord.area_acres), 0))
        .where(LandRecord.farmer_id == profile.id)
    )

    profile.total_land_acres = total_result.scalar_one()

    await db.commit()
    await db.refresh(land)

    return land


@router.get("/lands", response_model=list[LandResponse])
async def list_lands(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    profile = await get_farmer_profile(db, current_user.id)

    result = await db.execute(
        select(LandRecord)
        .where(LandRecord.farmer_id == profile.id)
        .order_by(LandRecord.created_at.desc())
    )
    lands = result.scalars().all()
    land_ids = [land.id for land in lands]
    docs_result = await db.execute(
        select(LandDocument).where(LandDocument.land_id.in_(land_ids)).order_by(LandDocument.uploaded_at.desc())
        if land_ids else select(LandDocument).where(LandDocument.id == -1)
    )
    documents_by_land: dict[int, list[LandDocument]] = {}
    for document in docs_result.scalars().all():
        documents_by_land.setdefault(document.land_id, []).append(document)
    return [
        {**{column.name: getattr(land, column.name) for column in LandRecord.__table__.columns},
         "documents": documents_by_land.get(land.id, [])}
        for land in lands
    ]


@router.get("/lands/{land_id}/documents/{document_id}/download")
async def download_own_land_document(
    land_id: int,
    document_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    result = await db.execute(
        select(LandDocument)
        .join(LandRecord, LandRecord.id == LandDocument.land_id)
        .join(FarmerProfile, FarmerProfile.id == LandRecord.farmer_id)
        .where(LandDocument.id == document_id, LandRecord.id == land_id, FarmerProfile.user_id == current_user.id)
    )
    document = result.scalar_one_or_none()
    if document is None:
        raise HTTPException(status_code=404, detail="Land document not found.")
    storage_root = (Path.cwd() / "storage" / "lands").resolve()
    file_path = (Path.cwd() / document.storage_key).resolve()
    if not file_path.is_relative_to(storage_root):
        raise HTTPException(status_code=403, detail="Invalid land document storage path.")
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Stored land document file not found.")
    return FileResponse(file_path, media_type=document.mime_type or "application/octet-stream", filename=document.original_filename)


@router.post(
    "/lands/{land_id}/crops",
    response_model=CropResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_crop(
    land_id: int,
    payload: CropCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    profile = await get_farmer_profile(db, current_user.id)

    land_result = await db.execute(
        select(LandRecord).where(
            LandRecord.id == land_id,
            LandRecord.farmer_id == profile.id,
        )
    )
    land = land_result.scalar_one_or_none()

    if land is None:
        raise HTTPException(
            status_code=404,
            detail="Land record not found.",
        )

    if payload.cultivated_area_acres > land.area_acres:
        raise HTTPException(
            status_code=400,
            detail="Cultivated area cannot exceed the land area.",
        )

    if (
        payload.sowing_date
        and payload.expected_harvest_date
        and payload.expected_harvest_date < payload.sowing_date
    ):
        raise HTTPException(
            status_code=400,
            detail="Expected harvest date cannot be before sowing date.",
        )

    if payload.season_id is not None:
        season_result = await db.execute(
            select(CropSeason).where(
                CropSeason.id == payload.season_id
            )
        )
        if season_result.scalar_one_or_none() is None:
            raise HTTPException(
                status_code=404,
                detail="Crop season not found.",
            )

    crop = CropRecord(
        land_id=land.id,
        **payload.model_dump(),
    )

    db.add(crop)
    await db.commit()
    await db.refresh(crop)
    return crop


@router.get("/crops", response_model=list[CropResponse])
async def list_crops(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    profile = await get_farmer_profile(db, current_user.id)

    result = await db.execute(
        select(CropRecord)
        .join(LandRecord, CropRecord.land_id == LandRecord.id)
        .where(LandRecord.farmer_id == profile.id)
        .order_by(CropRecord.created_at.desc())
    )
    return result.scalars().all()
