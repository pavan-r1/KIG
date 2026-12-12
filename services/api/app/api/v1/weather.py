import time
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.database.postgres import get_db
from app.models.farmer import FarmerProfile
from app.models.user import User

router = APIRouter(prefix="/weather", tags=["Weather"])
_CACHE: dict[tuple[float, float], tuple[float, dict]] = {}
_CACHE_TTL_SECONDS = 600


async def _coordinates_for_profile(db: AsyncSession, user: User) -> tuple[float, float] | None:
    profile = (await db.execute(select(FarmerProfile).where(FarmerProfile.user_id == user.id))).scalar_one_or_none()
    if profile is None:
        return None
    place = ", ".join(part for part in (profile.village, profile.district, profile.state, "India") if part)
    if not place:
        return None
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": place, "count": 1, "language": "en", "format": "json"})
        response.raise_for_status()
        matches = response.json().get("results") or []
    if not matches:
        return None
    return float(matches[0]["latitude"]), float(matches[0]["longitude"])


@router.get("/current")
async def current_weather(
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("farmer")),
):
    """Current conditions and a three-day forecast at consented GPS or profile location."""
    if (latitude is None) != (longitude is None):
        raise HTTPException(status_code=422, detail="Provide both latitude and longitude.")
    try:
        if latitude is None:
            coords = await _coordinates_for_profile(db, current_user)
            if coords is None:
                raise HTTPException(status_code=404, detail="No GPS coordinates or registered profile location are available.")
            latitude, longitude = coords
        key = (round(latitude, 3), round(longitude, 3))
        cached = _CACHE.get(key)
        now = time.monotonic()
        if cached and now - cached[0] < _CACHE_TTL_SECONDS:
            return {**cached[1], "cached": True}
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,precipitation,rain,weather_code,wind_speed_10m",
            "hourly": "temperature_2m,relative_humidity_2m,precipitation_probability,precipitation,rain,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,rain_sum,precipitation_probability_max,wind_speed_10m_max",
            "forecast_days": 3,
            "timezone": "auto",
        }
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.get("https://api.open-meteo.com/v1/forecast", params=params)
            response.raise_for_status()
            data = response.json()
    except HTTPException:
        raise
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="Weather data is temporarily unavailable.") from exc

    if not isinstance(data.get("current"), dict) or not isinstance(data.get("hourly"), dict) or not isinstance(data.get("daily"), dict):
        raise HTTPException(status_code=502, detail="Weather provider returned incomplete data.")
    result = {
        "latitude": data.get("latitude"), "longitude": data.get("longitude"),
        "timezone": data.get("timezone"), "current": data["current"],
        "hourly": data["hourly"], "daily": data["daily"],
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": "Open-Meteo", "source_url": "https://open-meteo.com/", "cached": False,
    }
    if len(_CACHE) >= 256:
        expired = [item for item, (stored_at, _) in _CACHE.items() if time.monotonic() - stored_at >= _CACHE_TTL_SECONDS]
        for item in expired:
            _CACHE.pop(item, None)
        if len(_CACHE) >= 256:
            _CACHE.pop(next(iter(_CACHE)))
    _CACHE[key] = (time.monotonic(), result)
    return result
