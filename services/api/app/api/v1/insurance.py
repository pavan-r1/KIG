
import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    File,
    Form,
    status,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.database.postgres import get_db
from app.models.user import User
from app.models.farmer import FarmerProfile
from app.models.land import LandRecord
from app.models.crop import CropRecord
from datetime import datetime, timezone
from app.ml.claim_assessment import assess_claim
from app.schemas.insurance import ClaimDocumentReviewRequest
from app.models.insurance import (
    InsuranceClaim,
    ClaimStatusHistory,
    ClaimDocument,
)
from app.models.claim_draft import ClaimDraft
from app.schemas.insurance import (
    ClaimCreate,
    ClaimResponse,
    ClaimReviewRequest,
    ClaimHistoryResponse,
)


router = APIRouter(prefix="/insurance", tags=["Crop Insurance"])


class ClaimDraftRequest(BaseModel):
    draft: dict | None = Field(default=None)


@router.get("/claim-draft")
async def get_claim_draft(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    profile = await get_farmer_profile(db, current_user.id)
    result = await db.execute(select(ClaimDraft).where(ClaimDraft.farmer_id == profile.id))
    draft = result.scalar_one_or_none()
    return {"draft": draft.draft_data if draft else None, "updated_at": draft.updated_at if draft else None}


@router.put("/claim-draft")
async def save_claim_draft(
    payload: ClaimDraftRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    import json

    profile = await get_farmer_profile(db, current_user.id)
    if payload.draft is None:
        result = await db.execute(select(ClaimDraft).where(ClaimDraft.farmer_id == profile.id))
        draft = result.scalar_one_or_none()
        if draft:
            await db.delete(draft)
            await db.commit()
        return {"saved": False}
    if len(json.dumps(payload.draft, ensure_ascii=False)) > 24000:
        raise HTTPException(status_code=413, detail="Claim draft is too large.")
    result = await db.execute(select(ClaimDraft).where(ClaimDraft.farmer_id == profile.id))
    draft = result.scalar_one_or_none()
    if draft is None:
        draft = ClaimDraft(farmer_id=profile.id, draft_data=payload.draft)
        db.add(draft)
    else:
        draft.draft_data = payload.draft
    await db.commit()
    await db.refresh(draft)
    return {"saved": True, "updated_at": draft.updated_at}

# File storage configuration
UPLOAD_DIR = Path("storage/claims")
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB

ALLOWED_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


# --------------------------------------------------
# COMMON HELPER FUNCTIONS
# --------------------------------------------------

async def get_farmer_profile(db: AsyncSession, user_id: int):
    result = await db.execute(
        select(FarmerProfile).where(
            FarmerProfile.user_id == user_id
        )
    )

    profile = result.scalar_one_or_none()

    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="Farmer profile not found.",
        )

    return profile


async def get_farmer_claim(
    db: AsyncSession,
    claim_id: int,
    farmer_id: int,
):
    result = await db.execute(
        select(InsuranceClaim).where(
            InsuranceClaim.id == claim_id,
            InsuranceClaim.farmer_id == farmer_id,
        )
    )

    claim = result.scalar_one_or_none()

    if claim is None:
        raise HTTPException(
            status_code=404,
            detail="Claim not found.",
        )

    return claim


async def get_claim_document(
    db: AsyncSession,
    claim_id: int,
    document_id: int,
):
    result = await db.execute(
        select(ClaimDocument).where(
            ClaimDocument.id == document_id,
            ClaimDocument.claim_id == claim_id,
        )
    )

    document = result.scalar_one_or_none()

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )

    return document


# --------------------------------------------------
# FARMER: SUBMIT INSURANCE CLAIM
# --------------------------------------------------

@router.post(
    "/claims",
    response_model=ClaimResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_claim(
    payload: ClaimCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    profile = await get_farmer_profile(db, current_user.id)

    crop_result = await db.execute(
        select(CropRecord)
        .join(LandRecord, CropRecord.land_id == LandRecord.id)
        .where(
            CropRecord.id == payload.crop_id,
            LandRecord.farmer_id == profile.id,
        )
    )

    crop = crop_result.scalar_one_or_none()

    if crop is None:
        raise HTTPException(
            status_code=404,
            detail="Crop not found in your registered land records.",
        )

    claim = InsuranceClaim(
        claim_number=f"KIG-{uuid.uuid4().hex[:12].upper()}",
        farmer_id=profile.id,
        crop_id=crop.id,
        policy_number=payload.policy_number,
        insurance_provider=payload.insurance_provider,
        incident_type=payload.incident_type,
        incident_description=payload.incident_description,
        estimated_loss_amount=payload.estimated_loss_amount,
        status="submitted",
    )

    db.add(claim)
    await db.flush()

    db.add(
        ClaimStatusHistory(
            claim_id=claim.id,
            previous_status=None,
            new_status="submitted",
            changed_by_user_id=current_user.id,
            remarks="Claim submitted by farmer.",
        )
    )

    try:
        await db.commit()
        await db.refresh(claim)
    except Exception:
        await db.rollback()
        raise

    return claim


# --------------------------------------------------
# FARMER: VIEW OWN CLAIMS
# --------------------------------------------------

@router.get(
    "/claims",
    response_model=list[ClaimResponse],
)
async def list_my_claims(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    profile = await get_farmer_profile(db, current_user.id)

    result = await db.execute(
        select(InsuranceClaim)
        .where(InsuranceClaim.farmer_id == profile.id)
        .order_by(InsuranceClaim.submitted_at.desc())
    )

    return result.scalars().all()


# --------------------------------------------------
# FARMER: VIEW CLAIM DETAILS
# --------------------------------------------------

@router.get(
    "/claims/{claim_id}",
    response_model=ClaimResponse,
)
async def get_my_claim(
    claim_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    profile = await get_farmer_profile(db, current_user.id)

    return await get_farmer_claim(
        db,
        claim_id,
        profile.id,
    )


# --------------------------------------------------
# FARMER: VIEW CLAIM HISTORY
# --------------------------------------------------

@router.get(
    "/claims/{claim_id}/history",
    response_model=list[ClaimHistoryResponse],
)
async def get_my_claim_history(
    claim_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    profile = await get_farmer_profile(db, current_user.id)

    await get_farmer_claim(
        db,
        claim_id,
        profile.id,
    )

    result = await db.execute(
        select(ClaimStatusHistory)
        .where(ClaimStatusHistory.claim_id == claim_id)
        .order_by(ClaimStatusHistory.changed_at.asc())
    )

    return result.scalars().all()


# --------------------------------------------------
# FARMER: UPLOAD CLAIM DOCUMENT
# --------------------------------------------------

@router.post(
    "/claims/{claim_id}/documents",
    status_code=status.HTTP_201_CREATED,
)
async def upload_claim_document(
    claim_id: int,
    document_type: str = Form(...),
    file: UploadFile = File(...),
    upload_latitude: float | None = Form(default=None, ge=-90, le=90),
    upload_longitude: float | None = Form(default=None, ge=-180, le=180),
    upload_gps_accuracy_meters: float | None = Form(default=None, ge=0),
    upload_location_captured_at: datetime | None = Form(default=None),
    upload_location_source: str | None = Form(default=None, max_length=30),
    upload_location_consent: bool = Form(default=False),
    current_user: User = Depends(require_roles("farmer")),
    db: AsyncSession = Depends(get_db),
):
    profile = await get_farmer_profile(db, current_user.id)

    claim = await get_farmer_claim(
        db,
        claim_id,
        profile.id,
    )

    if upload_location_consent and (upload_latitude is None) != (upload_longitude is None):
        raise HTTPException(status_code=422, detail="Both GPS coordinates are required.")
    if upload_location_consent and upload_latitude is not None and upload_location_source != "device_gps":
        raise HTTPException(status_code=422, detail="Precise coordinates must be tagged as device_gps.")

    extension = Path(file.filename or "").suffix.lower()

    if extension not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, JPG, JPEG and PNG files are allowed.",
        )

    if file.content_type != ALLOWED_TYPES[extension]:
        raise HTTPException(
            status_code=400,
            detail="Invalid file content type.",
        )

    upload_root = UPLOAD_DIR.resolve()
    claim_folder = upload_root / str(claim.id)
    claim_folder.mkdir(parents=True, exist_ok=True)

    safe_filename = f"{uuid.uuid4().hex}{extension}"
    file_path = claim_folder / safe_filename

    file_size = 0

    try:
        with file_path.open("wb") as output:
            while True:
                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                file_size += len(chunk)

                if file_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="Maximum file size is 10 MB.",
                    )

                output.write(chunk)

        # Store a relative path for portability.
        storage_key = file_path.relative_to(Path.cwd()).as_posix()

        document = ClaimDocument(
            claim_id=claim.id,
            document_type=document_type,
            original_filename=Path(file.filename or "document").name,
            storage_key=storage_key,
            mime_type=file.content_type,
            upload_latitude=upload_latitude if upload_location_consent else None,
            upload_longitude=upload_longitude if upload_location_consent else None,
            upload_gps_accuracy_meters=upload_gps_accuracy_meters if upload_location_consent else None,
            upload_location_captured_at=upload_location_captured_at if upload_location_consent else None,
            upload_location_source=upload_location_source if upload_location_consent else None,
            upload_location_consent=upload_location_consent,
        )

        db.add(document)
        await db.commit()
        await db.refresh(document)

        return {
            "message": "Document uploaded successfully.",
            "document": {
                "id": document.id,
                "claim_id": document.claim_id,
                "document_type": document.document_type,
                "original_filename": document.original_filename,
                "mime_type": document.mime_type,
                "uploaded_at": document.uploaded_at,
                "upload_latitude": document.upload_latitude,
                "upload_longitude": document.upload_longitude,
                "upload_gps_accuracy_meters": document.upload_gps_accuracy_meters,
                "upload_location_captured_at": document.upload_location_captured_at,
                "upload_location_source": document.upload_location_source,
                "upload_location_consent": document.upload_location_consent,
            },
        }

    except Exception:
        if file_path.exists():
            file_path.unlink()

        await db.rollback()
        raise

    finally:
        await file.close()


# --------------------------------------------------
# FARMER: VIEW OWN CLAIM DOCUMENTS
# --------------------------------------------------

@router.get(
    "/claims/{claim_id}/documents",
)
async def get_claim_documents(
    claim_id: int,
    current_user: User = Depends(require_roles("farmer")),
    db: AsyncSession = Depends(get_db),
):
    profile = await get_farmer_profile(db, current_user.id)

    await get_farmer_claim(
        db,
        claim_id,
        profile.id,
    )

    result = await db.execute(
        select(ClaimDocument)
        .where(ClaimDocument.claim_id == claim_id)
        .order_by(ClaimDocument.uploaded_at.desc())
    )

    documents = result.scalars().all()

    return {
        "claim_id": claim_id,
        "total_documents": len(documents),
        "documents": [
            {
                "id": doc.id,
                "document_type": doc.document_type,
                "original_filename": doc.original_filename,
                "mime_type": doc.mime_type,
                "uploaded_at": doc.uploaded_at,
                "upload_latitude": doc.upload_latitude,
                "upload_longitude": doc.upload_longitude,
                "upload_gps_accuracy_meters": doc.upload_gps_accuracy_meters,
                "upload_location_captured_at": doc.upload_location_captured_at,
                "upload_location_source": doc.upload_location_source,
                "upload_location_consent": doc.upload_location_consent,
                "verification_status": doc.verification_status,
                "verification_remarks": doc.verification_remarks,
                "verified_at": doc.verified_at,
            }
            for doc in documents
        ],
    }


@router.get(
    "/claims/{claim_id}/documents/{document_id}/download",
)
async def farmer_download_claim_document(
    claim_id: int,
    document_id: int,
    current_user: User = Depends(require_roles("farmer")),
    db: AsyncSession = Depends(get_db),
):
    profile = await get_farmer_profile(db, current_user.id)
    await get_farmer_claim(db, claim_id, profile.id)
    document = await get_claim_document(db, claim_id, document_id)

    storage_root = (Path.cwd() / UPLOAD_DIR).resolve()
    file_path = (Path.cwd() / document.storage_key).resolve()

    if not file_path.is_relative_to(storage_root):
        raise HTTPException(
            status_code=403,
            detail="Invalid document storage path.",
        )

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Stored document file not found.",
        )

    return FileResponse(
        path=str(file_path),
        media_type=document.mime_type or "application/octet-stream",
        filename=document.original_filename,
    )


# --------------------------------------------------
# OFFICER: VIEW ALL CLAIMS
# --------------------------------------------------

@router.get(
    "/officer/claims",
    response_model=list[ClaimResponse],
)
async def list_officer_claims(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("officer")),
):
    result = await db.execute(
        select(InsuranceClaim)
        .order_by(InsuranceClaim.submitted_at.desc())
    )

    return result.scalars().all()


@router.get("/officer/reports/summary")
async def officer_reports_summary(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("officer")),
):
    claims_result = await db.execute(select(InsuranceClaim))
    claims = claims_result.scalars().all()
    statuses: dict[str, dict[str, float | int]] = {}
    risk_bands = {"low": 0, "medium": 0, "high": 0, "unassessed": 0}
    for claim in claims:
        status = str(claim.status or "unknown").lower()
        bucket = statuses.setdefault(status, {"count": 0, "loss_amount": 0.0})
        bucket["count"] = int(bucket["count"]) + 1
        bucket["loss_amount"] = float(bucket["loss_amount"]) + float(claim.estimated_loss_amount or 0)
        if claim.ai_risk_score is None:
            risk_bands["unassessed"] += 1
        elif float(claim.ai_risk_score) < 35:
            risk_bands["low"] += 1
        elif float(claim.ai_risk_score) < 70:
            risk_bands["medium"] += 1
        else:
            risk_bands["high"] += 1

    documents_result = await db.execute(
        select(ClaimDocument.verification_status, func.count(ClaimDocument.id))
        .group_by(ClaimDocument.verification_status)
    )
    verification = {str(status or "unknown"): int(count) for status, count in documents_result.all()}
    return {
        "total_claims": len(claims),
        "total_estimated_loss": sum(float(claim.estimated_loss_amount or 0) for claim in claims),
        "status_distribution": statuses,
        "risk_distribution": risk_bands,
        "document_verification": verification,
    }


# --------------------------------------------------
# OFFICER: REVIEW CLAIM
# --------------------------------------------------

@router.patch(
    "/officer/claims/{claim_id}/review",
    response_model=ClaimResponse,
)
async def review_claim(
    claim_id: int,
    payload: ClaimReviewRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("officer")),
):
    result = await db.execute(
        select(InsuranceClaim).where(
            InsuranceClaim.id == claim_id
        )
    )

    claim = result.scalar_one_or_none()

    if claim is None:
        raise HTTPException(
            status_code=404,
            detail="Claim not found.",
        )

    if claim.status in ("approved", "rejected"):
        raise HTTPException(
            status_code=409,
            detail="This claim has already reached a final decision.",
        )

    previous_status = claim.status
    claim.status = payload.status

    db.add(
        ClaimStatusHistory(
            claim_id=claim.id,
            previous_status=previous_status,
            new_status=payload.status,
            changed_by_user_id=current_user.id,
            remarks=payload.remarks,
        )
    )

    try:
        await db.commit()
        await db.refresh(claim)
    except Exception:
        await db.rollback()
        raise

    return claim


# --------------------------------------------------
# OFFICER: VIEW CLAIM DOCUMENTS
# --------------------------------------------------

@router.get(
    "/officer/claims/{claim_id}/documents",
)
async def officer_get_claim_documents(
    claim_id: int,
    current_user: User = Depends(require_roles("officer")),
    db: AsyncSession = Depends(get_db),
):
    claim_result = await db.execute(
        select(InsuranceClaim).where(
            InsuranceClaim.id == claim_id
        )
    )

    claim = claim_result.scalar_one_or_none()

    if claim is None:
        raise HTTPException(
            status_code=404,
            detail="Claim not found.",
        )

    result = await db.execute(
        select(ClaimDocument)
        .where(ClaimDocument.claim_id == claim_id)
        .order_by(ClaimDocument.uploaded_at.desc())
    )

    documents = result.scalars().all()

    return {
        "claim_id": claim_id,
        "total_documents": len(documents),
        "documents": [
            {
                "id": doc.id,
                "claim_id": doc.claim_id,
                "document_type": doc.document_type,
                "original_filename": doc.original_filename,
                "mime_type": doc.mime_type,
                "uploaded_at": doc.uploaded_at,
                "upload_latitude": doc.upload_latitude,
                "upload_longitude": doc.upload_longitude,
                "upload_gps_accuracy_meters": doc.upload_gps_accuracy_meters,
                "upload_location_captured_at": doc.upload_location_captured_at,
                "upload_location_source": doc.upload_location_source,
                "upload_location_consent": doc.upload_location_consent,
                "verification_status": doc.verification_status,
                "verification_remarks": doc.verification_remarks,
                "verified_at": doc.verified_at,
            }
            for doc in documents
        ],
    }


# --------------------------------------------------
# OFFICER: DOWNLOAD CLAIM DOCUMENT
# --------------------------------------------------

@router.get(
    "/officer/claims/{claim_id}/documents/{document_id}/download",
)
async def officer_download_claim_document(
    claim_id: int,
    document_id: int,
    current_user: User = Depends(require_roles("officer")),
    db: AsyncSession = Depends(get_db),
):
    document = await get_claim_document(
        db,
        claim_id,
        document_id,
    )

    storage_root = (Path.cwd() / UPLOAD_DIR).resolve()
    file_path = (Path.cwd() / document.storage_key).resolve()

    # Prevent path traversal outside the claims storage directory.
    if not file_path.is_relative_to(storage_root):
        raise HTTPException(
            status_code=403,
            detail="Invalid document storage path.",
        )

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Stored document file not found.",
        )

    return FileResponse(
        path=str(file_path),
        media_type=document.mime_type or "application/octet-stream",
        filename=document.original_filename,
    )

@router.patch(
    "/officer/claims/{claim_id}/documents/{document_id}/verify",
    tags=["Crop Insurance"],
)
async def verify_claim_document(
    claim_id: int,
    document_id: int,
    payload: ClaimDocumentReviewRequest,
    current_user: User = Depends(require_roles("officer")),
    db: AsyncSession = Depends(get_db),
):
    document = await get_claim_document(
        db,
        claim_id,
        document_id,
    )

    document.verification_status = payload.verification_status
    document.verification_remarks = payload.verification_remarks
    document.verified_by_user_id = current_user.id
    document.verified_at = datetime.now(timezone.utc)

    try:
        await db.commit()
        await db.refresh(document)
    except Exception:
        await db.rollback()
        raise

    return {
        "message": "Document verification recorded successfully.",
        "document_id": document.id,
        "claim_id": document.claim_id,
        "verification_status": document.verification_status,
        "verification_remarks": document.verification_remarks,
        "verified_by_user_id": document.verified_by_user_id,
        "verified_at": document.verified_at,
    }

# --------------------------------------------------
# OFFICER: AI-ASSISTED CLAIM ASSESSMENT
# --------------------------------------------------

@router.post("/officer/claims/{claim_id}/assess")
async def assess_insurance_claim(
    claim_id: int,
    current_user: User = Depends(require_roles("officer")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(InsuranceClaim).where(
            InsuranceClaim.id == claim_id
        )
    )

    claim = result.scalar_one_or_none()

    if claim is None:
        raise HTTPException(
            status_code=404,
            detail="Claim not found.",
        )

    crop_result = await db.execute(
        select(CropRecord).where(
            CropRecord.id == claim.crop_id
        )
    )

    crop = crop_result.scalar_one_or_none()

    if crop is None:
        raise HTTPException(
            status_code=404,
            detail="Associated crop not found.",
        )

    land_result = await db.execute(
        select(LandRecord).where(
            LandRecord.id == crop.land_id
        )
    )

    land = land_result.scalar_one_or_none()

    if land is None:
        raise HTTPException(
            status_code=404,
            detail="Associated land not found.",
        )

    claimed_amount = float(
        claim.estimated_loss_amount or 0
    )
    land_area = float(land.area_acres or 1)
    previous_claims_result = await db.execute(
        select(func.count()).select_from(InsuranceClaim).where(
            InsuranceClaim.farmer_id == claim.farmer_id,
            InsuranceClaim.id != claim.id,
        )
    )
    previous_claims = int(previous_claims_result.scalar_one())
    documents_result = await db.execute(
        select(ClaimDocument).where(ClaimDocument.claim_id == claim.id)
    )
    documents = documents_result.scalars().all()
    has_location_evidence = any(
        document.upload_location_consent
        and document.upload_latitude is not None
        and document.upload_longitude is not None
        for document in documents
    )

    features = {
        "claimed_loss_amount": claimed_amount,
        "land_area_acres": land_area,
        "previous_claims": previous_claims,
        "claim_crop_area_ratio": (
            float(crop.cultivated_area_acres or 0)
            / land_area
        ),
        "evidence_location_present": int(has_location_evidence),
    }

    assessment = assess_claim(features)

    claim.ai_risk_score = assessment["risk_score"]

    claim.ai_assessment_summary = (
        f"Prototype risk level: {assessment['risk_level']}. "
        f"{assessment['explanation']}"
    )

    try:
        await db.commit()
        await db.refresh(claim)
    except Exception:
        await db.rollback()
        raise

    return {
        "claim_id": claim.id,
        "claim_number": claim.claim_number,
        "risk_score": assessment["risk_score"],
        "risk_level": assessment["risk_level"],
        "model_type": assessment["model_type"],
        "features_used": features,
        "explanation": assessment["explanation"],
        "warning": (
            "Prototype trained on synthetic data. "
            "Do not use for real claim decisions."
        ),
    }

@router.get("/officer/claims/{claim_id}/farmer-details")
async def get_claim_farmer_details(
    claim_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("officer")),
):
    # 1. Find the insurance claim
    claim_result = await db.execute(
        select(InsuranceClaim).where(
            InsuranceClaim.id == claim_id
        )
    )
    claim = claim_result.scalar_one_or_none()

    if claim is None:
        raise HTTPException(
            status_code=404,
            detail="Insurance claim not found.",
        )

    # 2. Find the farmer profile
    profile_result = await db.execute(
        select(FarmerProfile).where(
            FarmerProfile.id == claim.farmer_id
        )
    )
    profile = profile_result.scalar_one_or_none()

    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="Farmer profile not found.",
        )

    # 3. Find the farmer's user account
    user_result = await db.execute(
        select(User).where(
            User.id == profile.user_id
        )
    )
    farmer_user = user_result.scalar_one_or_none()

    if farmer_user is None:
        raise HTTPException(
            status_code=404,
            detail="Farmer user account not found.",
        )

    # 4. Get all land records belonging to this farmer
    lands_result = await db.execute(
        select(LandRecord)
        .where(LandRecord.farmer_id == profile.id)
        .order_by(LandRecord.created_at.desc())
    )
    lands = lands_result.scalars().all()

    # 5. Get the crop associated with this insurance claim
    crop_result = await db.execute(
        select(CropRecord).where(
            CropRecord.id == claim.crop_id,
            CropRecord.land_id.in_(
                select(LandRecord.id).where(
                    LandRecord.farmer_id == profile.id
                )
            ),
        )
    )
    crop = crop_result.scalar_one_or_none()

    if crop is None:
        raise HTTPException(
            status_code=404,
            detail="Claim crop record not found.",
        )

    # 6. Find the land associated with the claimed crop
    crop_land = next(
        (land for land in lands if land.id == crop.land_id),
        None,
    )

    documents_result = await db.execute(
        select(ClaimDocument)
        .where(ClaimDocument.claim_id == claim.id)
        .order_by(ClaimDocument.uploaded_at.desc())
    )
    submitted_documents = documents_result.scalars().all()

    return {
        "claim_id": claim.id,
        "claim_number": claim.claim_number,
        "claim_submission": {
            "policy_number": claim.policy_number,
            "insurance_provider": claim.insurance_provider,
            "incident_type": claim.incident_type,
            "incident_description": claim.incident_description,
            "estimated_loss_amount": claim.estimated_loss_amount,
            "status": claim.status,
            "submitted_at": claim.submitted_at,
            "updated_at": claim.updated_at,
        },
        "documents": [
            {
                "id": document.id,
                "document_type": document.document_type,
                "original_filename": document.original_filename,
                "mime_type": document.mime_type,
                "uploaded_at": document.uploaded_at,
                "upload_latitude": document.upload_latitude,
                "upload_longitude": document.upload_longitude,
                "upload_gps_accuracy_meters": document.upload_gps_accuracy_meters,
                "upload_location_captured_at": document.upload_location_captured_at,
                "upload_location_source": document.upload_location_source,
                "upload_location_consent": document.upload_location_consent,
                "verification_status": document.verification_status,
                "verification_remarks": document.verification_remarks,
            }
            for document in submitted_documents
        ],
        "farmer": {
            "id": profile.id,
            "user_id": farmer_user.id,
            "full_name": farmer_user.full_name,
            "phone_number": farmer_user.phone_number,
            "email": farmer_user.email,
            "father_or_guardian_name": profile.father_or_guardian_name,
            "village": profile.village,
            "taluk": profile.taluk,
            "district": profile.district,
            "state": profile.state,
            "postal_code": profile.postal_code,
            "total_land_acres": profile.total_land_acres,
        },
        "lands": [
            {
                "id": land.id,
                "survey_number": land.survey_number,
                "village": land.village,
                "taluk": land.taluk,
                "district": land.district,
                "state": land.state,
                "area_acres": land.area_acres,
                "soil_type": land.soil_type,
                "irrigation_source": land.irrigation_source,
                "created_at": land.created_at,
            }
            for land in lands
        ],
        "claimed_crop": {
            "id": crop.id,
            "land_id": crop.land_id,
            "season_id": crop.season_id,
            "crop_name": crop.crop_name,
            "crop_variety": crop.crop_variety,
            "sowing_date": crop.sowing_date,
            "expected_harvest_date": crop.expected_harvest_date,
            "cultivated_area_acres": crop.cultivated_area_acres,
            "status": crop.status,
            "land": (
                {
                    "survey_number": crop_land.survey_number,
                    "village": crop_land.village,
                    "taluk": crop_land.taluk,
                    "district": crop_land.district,
                    "area_acres": crop_land.area_acres,
                }
                if crop_land else None
            ),
        },
    }
