"""Small shared Open-Meteo client (forecast + ERA5 archive) with caching.

Used by the weather page, the FAO-56 irrigation water balance and growing-degree-day stages.
No values are invented here: missing values stay None.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any, Dict, List, Optional, Sequence

import httpx
from cachetools import TTLCache

logger = logging.getLogger("agrisense.open_meteo")

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
TIMEZONE = "Asia/Kolkata"

PRIMARY_MODEL = "ecmwf_ifs025"
MODEL_LABELS = {
    "ecmwf_ifs025": "ECMWF IFS 0.25° (~25 km grid)",
    "best_match": "Open-Meteo best match (mix of national and global models)",
    "era5": "ERA5 reanalysis (~25 km grid)",
}
MODEL_GRIDS = {
    "ecmwf_ifs025": "0.25° (~25 km)",
    "best_match": "varies by model (about 2-25 km)",
}

_forecast_cache: TTLCache = TTLCache(maxsize=256, ttl=900)
_archive_cache: TTLCache = TTLCache(maxsize=128, ttl=7 * 24 * 3600)


class WeatherDataError(RuntimeError):
    pass


def _key(*parts: Any) -> str:
    return "|".join(str(p) for p in parts)


async def fetch_forecast(
    latitude: float,
    longitude: float,
    *,
    daily: Sequence[str] = (),
    hourly: Sequence[str] = (),
    current: Sequence[str] = (),
    past_days: int = 0,
    forecast_days: int = 7,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """Forecast API call. Tries ECMWF IFS 0.25°, then Open-Meteo best match; the model used is returned."""
    lat, lon = round(latitude, 3), round(longitude, 3)
    cache_key = _key("f", lat, lon, ",".join(daily), ",".join(hourly), ",".join(current), past_days, forecast_days)
    if use_cache and cache_key in _forecast_cache:
        return _forecast_cache[cache_key]

    params: Dict[str, Any] = {
        "latitude": lat,
        "longitude": lon,
        "timezone": TIMEZONE,
        "past_days": past_days,
        "forecast_days": forecast_days,
    }
    if daily:
        params["daily"] = ",".join(daily)
    if hourly:
        params["hourly"] = ",".join(hourly)
    if current:
        params["current"] = ",".join(current)

    errors: List[str] = []
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        for model in (PRIMARY_MODEL, "best_match"):
            query = dict(params)
            if model != "best_match":
                query["models"] = model
            try:
                response = await client.get(FORECAST_URL, params=query)
                response.raise_for_status()
                data = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                errors.append(f"{model}: {exc}")
                logger.warning("Open-Meteo forecast (%s) failed: %s", model, exc)
                continue
            data["_model"] = model
            data["_model_label"] = MODEL_LABELS[model]
            _forecast_cache[cache_key] = data
            return data
    raise WeatherDataError("Weather forecast unavailable: " + "; ".join(errors))


async def fetch_archive_daily(
    latitude: float, longitude: float, start: date, end: date, daily: Sequence[str]
) -> Dict[str, Any]:
    """ERA5-based daily archive (about 5 days behind real time)."""
    lat, lon = round(latitude, 2), round(longitude, 2)
    cache_key = _key("a", lat, lon, start, end, ",".join(daily))
    if cache_key in _archive_cache:
        return _archive_cache[cache_key]
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": ",".join(daily),
        "timezone": TIMEZONE,
    }
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.get(ARCHIVE_URL, params=params)
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise WeatherDataError(f"Historical weather unavailable: {exc}") from exc
    _archive_cache[cache_key] = data
    return data


def daily_rows(data: Dict[str, Any]) -> List[Dict[str, Optional[float]]]:
    """Turn Open-Meteo's column arrays into one dict per day (missing values stay None)."""
    block = data.get("daily") or {}
    times = block.get("time") or []
    rows = []
    for i, day in enumerate(times):
        row: Dict[str, Any] = {"date": day}
        for name, values in block.items():
            if name == "time":
                continue
            row[name] = values[i] if i < len(values) else None
        rows.append(row)
    return rows
