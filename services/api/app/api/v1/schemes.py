from typing import Any
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.database.postgres import get_db
from app.models.user import User
from app.models.farmer import FarmerProfile
from app.models.land import LandRecord
from app.models.crop import CropRecord

router = APIRouter(prefix="/schemes", tags=["Government Schemes"])


def _safe_str(obj: Any, *attrs: str) -> str | None:
    for attr in attrs:
        val = getattr(obj, attr, None)
        if val is not None and str(val).strip():
            return str(val).strip()
    return None


@router.get("/recommended")
async def get_recommended_schemes(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    profile_res = await db.execute(
        select(FarmerProfile).where(FarmerProfile.user_id == current_user.id)
    )
    profile = profile_res.scalar_one_or_none()

    lands: list[LandRecord] = []
    crops: list[CropRecord] = []

    if profile is not None:
        lands_res = await db.execute(
            select(LandRecord).where(LandRecord.farmer_id == profile.id)
        )
        lands = list(lands_res.scalars().all())

        crops_res = await db.execute(
            select(CropRecord)
            .join(LandRecord, CropRecord.land_id == LandRecord.id)
            .where(LandRecord.farmer_id == profile.id)
        )
        crops = list(crops_res.scalars().all())

    state = _safe_str(profile, "state") or "Karnataka"
    district = _safe_str(profile, "district")
    farmer_type = _safe_str(profile, "farmer_type", "category")
    total_acres = float(getattr(profile, "total_land_acres", 0) or 0)
    if total_acres <= 0 and lands:
        total_acres = sum(float(getattr(l, "area_acres", 0) or 0) for l in lands)

    crop_names = sorted(
        {
            name
            for c in crops
            if (name := _safe_str(c, "crop_name", "name", "variety"))
        }
    )

    has_land = total_acres > 0 or len(lands) > 0
    has_crops = len(crops) > 0
    is_karnataka = "karnataka" in state.lower()

    schemes = [
        {
            "id": "pmfby",
            "name": "Pradhan Mantri Fasal Bima Yojana (PMFBY)",
            "category": "Insurance",
            "level": "Central",
            "matched": has_crops or has_land,
            "matchReason": (
                f"Matched to your active cultivation ({', '.join(crop_names)}) across {round(total_acres, 2)} acres"
                if crop_names
                else (
                    f"Matched to your {round(total_acres, 2)} acres of registered farmland"
                    if has_land
                    else "Add a land parcel and sown crop in your profile for tailored seasonal alerts"
                )
            ),
            "summary": "Crop insurance protection against non-preventable natural risks such as drought, dry spells, floods, inundation, pests/diseases, and post-harvest losses.",
            "benefit": "Low farmer premium cap (2% for Kharif, 1.5% for Rabi, 5% for commercial/horticultural crops) with actuarial premium subsidy.",
            "eligibility": [
                "Farmers (including sharecroppers and tenant farmers) growing notified crops in notified areas.",
                "Land ownership or valid tenancy/cultivation records for the insured plot.",
                "Enrollment completed before the seasonal cut-off deadline.",
            ],
            "documents": [
                "Land record (RTC / Pahani) or tenancy/sowing certificate",
                "Aadhaar / identity proof & bank account passbook",
                "Sowing declaration / crop details",
            ],
            "portalUrl": "https://pmfby.gov.in/",
            "portalLabel": "Official PMFBY Portal",
        },
        {
            "id": "pm-kisan",
            "name": "PM-KISAN (Pradhan Mantri Kisan Samman Nidhi)",
            "category": "Income & Credit",
            "level": "Central",
            "matched": has_land,
            "matchReason": (
                f"Matched to your registered landholding ({round(total_acres, 2)} acres)"
                if has_land
                else "Requires cultivable landholding recorded in your farmer profile"
            ),
            "summary": "Direct income support transferred to eligible landholding farmer families to assist with recurring crop and cultivation expenses.",
            "benefit": "₹6,000 per year in three equal installments of ₹2,000 directly into Aadhaar-seeded bank accounts.",
            "eligibility": [
                "Cultivable landholding recorded in the family's name as per state land records.",
                "Active bank account linked with Aadhaar and completed e-KYC.",
                "Excludes statutory exclusion categories defined under scheme guidelines.",
            ],
            "documents": [
                "Aadhaar number & e-KYC verification",
                "Land ownership records (RTC / Pahani)",
                "Active bank account details",
            ],
            "portalUrl": "https://pmkisan.gov.in/",
            "portalLabel": "Official PM-KISAN Portal",
        },
        {
            "id": "kcc",
            "name": "Kisan Credit Card (KCC) & Interest Subvention",
            "category": "Income & Credit",
            "level": "Central",
            "matched": has_land or has_crops,
            "matchReason": (
                f"Supports working-capital credit for {len(lands)} parcel(s) / {len(crops)} active crop record(s)"
                if (has_land or has_crops)
                else "Available to owner cultivators, tenant farmers, and sharecroppers"
            ),
            "summary": "Flexible working-capital credit line for seasonal crop production, post-harvest needs, and allied agricultural/animal husbandry activities.",
            "benefit": "Timely short-term agricultural credit at concessional interest rates subject to timely repayment and scheme norms.",
            "eligibility": [
                "Owner cultivators, tenant farmers, oral lessees, and sharecroppers.",
                "Self-Help Groups (SHGs) or Joint Liability Groups (JLGs) of farmers.",
            ],
            "documents": [
                "Identity and address proof",
                "Landholding / cultivation proof & cropping pattern",
                "Passport-size photograph & bank KYC",
            ],
            "portalUrl": "https://www.myscheme.gov.in/",
            "portalLabel": "Browse on myScheme",
        },
        {
            "id": "pmksy-pdmc",
            "name": "PMKSY – Per Drop More Crop (Micro-Irrigation)",
            "category": "Irrigation & Input",
            "level": "Karnataka State",
            "matched": is_karnataka and has_land,
            "matchReason": (
                f"Matched for {district or state} farmland ({round(total_acres, 2)} acres) under Karnataka micro-irrigation support"
                if (is_karnataka and has_land)
                else "Available for Karnataka land parcels with assured irrigation source"
            ),
            "summary": "Supports drip and sprinkler irrigation systems to improve water-use efficiency and reduce pumping/input costs per hectare.",
            "benefit": "Subsidy assistance on eligible drip/sprinkler kits as per state/central horticulture & agriculture guidelines.",
            "eligibility": [
                "Farmers with assured water source/irrigation availability on the farm parcel.",
                "Valid land records and active registration on state agriculture/horticulture portals.",
            ],
            "documents": [
                "RTC / Pahani land record",
                "Water source / borewell or irrigation details",
                "Bank & ID details + quotation/vendor norms",
            ],
            "portalUrl": "https://raitamitra.karnataka.gov.in/",
            "portalLabel": "Raitha Mitra (Karnataka)",
        },
    ]

    return {
        "profileSummary": {
            "state": state,
            "district": district,
            "farmerType": farmer_type,
            "totalLandAcres": round(total_acres, 2),
            "landCount": len(lands),
            "cropCount": len(crops),
            "crops": crop_names,
        },
        "schemes": schemes,
    }
