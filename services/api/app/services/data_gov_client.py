import os
from typing import Any

import httpx


DEFAULT_DATA_GOV_RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"


def get_data_gov_base_url() -> str:
    # The deployed dataset is configured in .env; retain the known AGMARKNET ID as fallback.
    resource_id = os.getenv("DATA_GOV_RESOURCE_ID", DEFAULT_DATA_GOV_RESOURCE_ID).strip()
    if not resource_id or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-" for char in resource_id):
        raise ValueError("DATA_GOV_RESOURCE_ID must be a valid resource identifier.")
    return f"https://api.data.gov.in/resource/{resource_id}"


async def fetch_records(
    limit: int = 100,
    state: str | None = None,
    commodity: str | None = None,
    offset: int = 0,
) -> dict[str, Any]:
    """
    Fetch official mandi records from data.gov.in.
    Supports filtering by state and commodity.
    """

    api_key = os.getenv("DATA_GOV_API_KEY")

    params: dict[str, Any] = {
    "format": "json",
    "limit": limit,
        "offset": offset,
}
    if api_key:
        params["api-key"] = api_key

    if state:
        params["filters[state]"] = state

    if commodity:
        params["filters[commodity]"] = commodity

    timeout = httpx.Timeout(
        60.0,
        connect=15.0,
    )

    headers = {
        "User-Agent": "Mozilla/5.0",
    }

    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            headers=headers,
            http2=False,
        ) as client:
            response = await client.get(
                get_data_gov_base_url(),
                params=params,
            )

            response.raise_for_status()
            payload = response.json()

            records = payload.get("records", [])

            return {
                "success": True,
                "source": "data.gov.in",
                "records_fetched": len(records),
                "records": records,
                "error": None,
            }

    except httpx.TimeoutException:
        return {
            "success": False,
            "source": "data.gov.in",
            "records_fetched": 0,
            "records": [],
            "error": "API request timed out.",
        }

    except httpx.HTTPStatusError as exc:
        return {
            "success": False,
            "source": "data.gov.in",
            "records_fetched": 0,
            "records": [],
            "error": f"HTTP error: {exc.response.status_code}",
        }

    except httpx.RequestError as exc:
        return {
            "success": False,
            "source": "data.gov.in",
            "records_fetched": 0,
            "records": [],
            "error": f"Connection error: {type(exc).__name__}",
        }

    except (ValueError, TypeError, AttributeError):
        return {
            "success": False,
            "source": "data.gov.in",
            "records_fetched": 0,
            "records": [],
            "error": "Invalid API response.",
        }
async def fetch_all_records(
    state: str | None = None,
    commodity: str | None = None,
    page_size: int = 100,
    max_pages: int = 20,
) -> dict[str, Any]:
    """
    Fetch records in multiple pages.
    Keeps the existing fetch_records function unchanged.
    """

    all_records: list[dict[str, Any]] = []
    offset = 0

    for _ in range(max_pages):
        result = await fetch_records(
            limit=page_size,
            state=state,
            commodity=commodity,
            offset=offset,
        )

        if not result.get("success"):
            return {
                "success": False,
                "source": "data.gov.in",
                "records_fetched": len(all_records),
                "records": all_records,
                "error": result.get("error"),
            }

        records = result.get("records", [])

        if not records:
            break

        all_records.extend(records)
        offset += len(records)

        if len(records) < page_size:
            break

    return {
        "success": True,
        "source": "data.gov.in",
        "records_fetched": len(all_records),
        "records": all_records,
        "error": None,
    }
