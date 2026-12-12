from datetime import date, datetime, timedelta
import time
from typing import Any
from zoneinfo import ZoneInfo
from fastapi import APIRouter, HTTPException, Query

from app.services.data_gov_client import fetch_all_records, fetch_records


router = APIRouter(
    prefix="/mandi",
    tags=["Mandi Live Feed"],
)
_COMMODITY_CACHE: tuple[float, list[str]] | None = None


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


@router.get("/commodities")
async def list_live_commodities(search: str | None = Query(default=None, min_length=1, max_length=100)):
    """Return distinct commodity names actually present in the configured AGMARKNET feed."""
    global _COMMODITY_CACHE
    now = time.monotonic()
    if not search and _COMMODITY_CACHE and now - _COMMODITY_CACHE[0] < 1800:
        return {"commodities": _COMMODITY_CACHE[1], "source": "data.gov.in (AGMARKNET)", "cached": True}
    result = await fetch_records(limit=500 if not search else 100, commodity=search.strip() if search else None)
    if not result.get("success"):
        raise HTTPException(status_code=502, detail=result.get("error") or "The market commodity feed is unavailable.")
    names = sorted({str(row.get("commodity", "")).strip() for row in result.get("records", []) if str(row.get("commodity", "")).strip()}, key=str.casefold)
    if not search:
        _COMMODITY_CACHE = (now, names)
    return {"commodities": names, "source": "data.gov.in (AGMARKNET)", "cached": False}


@router.get("/live-prices")
async def get_live_mandi_prices(
    commodity: str = Query(..., min_length=1, max_length=120),
    state: str | None = Query(default=None, max_length=120),
    search: str | None = Query(default=None, max_length=120),
    district: str | None = Query(default=None, max_length=120),
    market: str | None = Query(default=None, max_length=120),
    variety: str | None = Query(default=None, max_length=120),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    period_days: int | None = Query(default=None, ge=7, le=30),
    limit: int = Query(default=100, ge=1, le=500),
):
    clean_commodity = (commodity.split("(")[0].strip() or commodity.strip()).lower()
    clean_state = state.strip() if state and state.strip().lower() != "all" else None

    page_size = min(limit, 100)
    max_pages = max(1, (limit + page_size - 1) // page_size)
    api_res = await fetch_all_records(
        state=clean_state,
        commodity=commodity.split("(")[0].strip() or commodity.strip(),
        page_size=page_size,
        max_pages=max_pages,
    )

    if not api_res.get("success"):
        raise HTTPException(
            status_code=502,
            detail=api_res.get("error") or "Failed to fetch live mandi records from data.gov.in.",
        )

    records: list[dict[str, Any]] = api_res.get("records", [])

    # Fallback 1: broader rows for the selected state, matching commodity case-insensitively
    if not records and clean_state:
        state_res = await fetch_all_records(
            state=clean_state,
            commodity=None,
            page_size=page_size,
            max_pages=max_pages,
        )
        if state_res.get("success"):
            state_records = state_res.get("records", [])
            matched = [
                r
                for r in state_records
                if clean_commodity in str(r.get("commodity", "")).lower()
            ]
            records = matched

    # Fallback 2: unfiltered latest feed rows matching commodity case-insensitively
    if not records:
        broad_res = await fetch_all_records(
            state=None,
            commodity=None,
            page_size=page_size,
            max_pages=max_pages,
        )
        if broad_res.get("success"):
            broad_records = broad_res.get("records", [])
            matched = [
                r
                for r in broad_records
                if clean_commodity in str(r.get("commodity", "")).lower()
            ]
            records = matched

    if search and search.strip():
        q = search.strip().lower()
        records = [
            r
            for r in records
            if q in str(r.get("market", "")).lower()
            or q in str(r.get("district", "")).lower()
            or q in str(r.get("state", "")).lower()
        ]

    if district and district.strip():
        q = district.strip().casefold()
        records = [r for r in records if q in str(r.get("district", "")).casefold()]
    if market and market.strip():
        q = market.strip().casefold()
        records = [r for r in records if q in str(r.get("market", "")).casefold()]
    if variety and variety.strip():
        q = variety.strip().casefold()
        records = [r for r in records if q in str(r.get("variety", "")).casefold()]

    def record_date(record: dict[str, Any]) -> date | None:
        raw = str(record.get("arrival_date") or "")
        for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(raw, fmt).date()
            except ValueError:
                continue
        return None

    if date_from:
        records = [r for r in records if record_date(r) is not None and record_date(r) >= date_from]
    if date_to:
        records = [r for r in records if record_date(r) is not None and record_date(r) <= date_to]

    def sort_date(record: dict[str, Any]) -> datetime:
        raw = str(record.get("arrival_date") or "")
        for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(raw, fmt)
            except ValueError:
                pass
        return datetime.min

    records.sort(key=sort_date, reverse=True)
    latest_available_date = str(records[0].get("arrival_date") or "Date unavailable").strip() if records else None
    if period_days is not None:
        cutoff = datetime.now(ZoneInfo("Asia/Kolkata")).date() - timedelta(days=period_days)
        records = [r for r in records if sort_date(r).date() >= cutoff]
    comparisons: list[dict[str, Any]] = []
    trend_points: list[dict[str, Any]] = []
    modal_vals: list[float] = []
    min_vals: list[float] = []
    max_vals: list[float] = []

    for r in records:
        modal = _to_float(r.get("modal_price"))
        if modal is None:
            continue
        min_p = _to_float(r.get("min_price"))
        max_p = _to_float(r.get("max_price"))
        arrival_date = str(r.get("arrival_date") or "Date unavailable").strip()

        arrivals_raw = next((r.get(key) for key in ("arrivals", "arrival", "arrivals_tonnes", "arrival_quantity") if r.get(key) not in (None, "")), None)
        arrivals = _to_float(str(arrivals_raw).replace(",", "")) if arrivals_raw is not None else None
        arrival_unit = next((str(r[key]) for key in ("arrival_unit", "arrivals_unit", "unit") if r.get(key)), None)

        modal_vals.append(modal)
        if min_p is not None:
            min_vals.append(min_p)
        if max_p is not None:
            max_vals.append(max_p)

        comparisons.append(
            {
                "market": str(r.get("market") or "Unknown APMC").strip(),
                "district": str(r.get("district") or "—").strip(),
                "state": str(r.get("state") or "—").strip(),
                "variety": str(r.get("variety") or "").strip() or None,
                "arrivalsQuantity": arrivals,
                "arrivalsUnit": arrival_unit,
                "arrivalDate": arrival_date,
                "minPrice": min_p,
                "maxPrice": max_p,
                "modalPrice": modal,
                "recordSource": "data.gov.in (AGMARKNET)",
                "recordSourceUrl": "https://data.gov.in/",
            }
        )

    if records:
        selected_market = str(records[0].get("market") or "")
        selected_district = str(records[0].get("district") or "")
        same_market = [r for r in records if str(r.get("market") or "") == selected_market and str(r.get("district") or "") == selected_district]
        for row in reversed(same_market[-(period_days or 7):]):
            modal = _to_float(row.get("modal_price"))
            if modal is None:
                continue
            trend_points.append({
                "date": str(row.get("arrival_date") or "Date unavailable"),
                "modal": modal,
                "min": _to_float(row.get("min_price")) or modal,
                "max": _to_float(row.get("max_price")) or modal,
            })

    if not modal_vals:
        reason = (
            f"No {commodity} price observations were found in the selected {period_days}-day window."
            if latest_available_date and period_days
            else f"No matching {commodity} price observations were returned by the feed."
        )
        return {
            "commodity": commodity,
            "dataStatus": "live",
            "periodDays": period_days,
            "lastUpdated": None,
            "latestAvailableDate": latest_available_date,
            "source": "data.gov.in Live Feed (AGMARKNET)",
            "sourceUrl": "https://data.gov.in/",
            "message": reason,
            "summary": None,
            "historicalTrend": [],
            "marketComparisons": [],
        }

    latest_date = str(records[0].get("arrival_date") or "Date unavailable").strip()
    avg_modal = round(sum(modal_vals) / len(modal_vals), 2)

    return {
        "commodity": commodity,
        "dataStatus": "live",
        "periodDays": period_days,
        "trendMarket": f"{selected_market}, {selected_district}" if records else None,
        "lastUpdated": latest_date,
        "source": "data.gov.in Live Feed",
        "sourceUrl": "https://data.gov.in/",
        "summary": {
            "modalPrice": avg_modal,
            "minPrice": min(min_vals) if min_vals else min(modal_vals),
            "maxPrice": max(max_vals) if max_vals else max(modal_vals),
            "change7d": None,
            "trend": "unknown",
        },
        "historicalTrend": trend_points,
        "marketComparisons": comparisons,
    }
