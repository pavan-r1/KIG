from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.postgres import get_db
from app.core.dependencies import require_roles
from app.services.mandi_sync_service import sync_mandi_data


router = APIRouter(
    prefix="/mandi-sync",
    tags=["Automated Mandi Data Sync"],
)


@router.post("/run")
async def run_mandi_sync(
    state: str = Query(default="Karnataka", min_length=2, max_length=100),
    commodity: str = Query(default="Tomato", min_length=2, max_length=100),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_roles("admin")),
):
    try:
        result = await sync_mandi_data(
            db=db,
            state=state,
            commodity=commodity,
        )

        return result

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Mandi synchronization failed. Check backend logs.",
        ) from exc
