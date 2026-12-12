from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.data_gov_import import import_official_mandi_prices
from app.services.external_mandi_import import import_mandi_prices


async def sync_mandi_data(
    db: AsyncSession,
    state: str = "Karnataka",
    commodity: str = "Tomato",
) -> dict[str, Any]:

    # Step 1: Attempt official data source and import
    official_result = await import_official_mandi_prices(
        db=db,
        state=state,
        commodity_name=commodity,
    )

    # Step 2: Use official source when matching records exist
    if (
        official_result.get("success")
        and official_result.get("commodity_records_found", 0) > 0
    ):
        return {
            "success": True,
            "state": state,
            "commodity": commodity,
            "primary_source": "data.gov.in",
            "primary_source_status": "completed",
            "fallback_source": "community_mandi_api",
            "fallback_status": "not_run",
            "result": official_result,
            "message": "Official mandi data import completed.",
        }

    # Step 3: Fallback to community source
    fallback_result = await import_mandi_prices(
        db=db,
        state=state,
        commodity_name=commodity,
    )

    return {
        "success": True,
        "state": state,
        "commodity": commodity,
        "primary_source": "data.gov.in",
        "primary_source_status": (
            "unavailable"
            if not official_result.get("success")
            else "no_matching_records"
        ),
        "official_result": official_result,
        "fallback_source": "community_mandi_api",
        "fallback_status": "completed",
        "result": fallback_result,
        "message": (
            "Official source unavailable or had no matching records. "
            "Community source import completed."
        ),
    }
