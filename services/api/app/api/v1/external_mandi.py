from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.postgres import get_db
from app.core.dependencies import require_roles
from app.services.external_mandi_import import import_mandi_prices


router = APIRouter(
    prefix="/external-mandi",
    tags=["External Mandi Data Import"],
)


@router.post("/import")
async def trigger_mandi_import(
    state: str = Query(default="Karnataka", min_length=2, max_length=100),
    commodity: str = Query(default="Tomato", min_length=2, max_length=100),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_roles("admin")),
):
    try:
        result = await import_mandi_prices(
            db=db,
            state=state,
            commodity_name=commodity,
        )

        return {
            "message": "External mandi data import completed.",
            "state": state,
            "commodity": commodity,
            "result": result,
        }

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="External mandi import failed. Check backend logs.",
        ) from exc
