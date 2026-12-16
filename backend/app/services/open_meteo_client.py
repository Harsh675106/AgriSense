"""Small shared Open-Meteo client (forecast + ERA5 archive) with caching.

Used by the weather page, the FAO-56 irrigation water balance and growing-degree-day stages.
No values are invented here: missing values stay None.

Open-Meteo's free API limits calls per server address (numbers in weather_store.py). On a shared host
such as Render's free plan other apps use the same address, so the app is built to keep working:
- responses are kept in memory and in the database: forecasts for 1 hour, history for a day
  (last 3 months, still preliminary) or a year;
- a refused request ("429 Too Many Requests") is not repeated with the second model, which would only
  use more of the same limit; a per-minute refusal is retried once after a short wait;
- when Open-Meteo refuses or fails, a forecast saved earlier the same day (at most 6 hours old) is used
  and marked with the time it was saved (`_stale_note`); saved history is used at any age;
- error messages are short and never contain the request URL.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx
from cachetools import TTLCache

from app.services import weather_store

logger = logging.getLogger("agrisense.open_meteo")

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
TIMEZONE = "Asia/Kolkata"
IST = timezone(timedelta(hours=5, minutes=30))  # India has no daylight saving; zoneinfo needs tzdata on Windows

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

FORECAST_FRESH = timedelta(hours=1)  # ECMWF IFS runs every 6 hours, so a forecast an hour old is current
FORECAST_STALE_MAX = timedelta(hours=6)  # oldest saved forecast used when Open-Meteo refuses (same day only)
ARCHIVE_RECENT_DAYS = 90  # ERA5 data stays preliminary for about 3 months
MINUTE_LIMIT_RETRY_S = 5.0

_forecast_cache: TTLCache = TTLCache(maxsize=256, ttl=900)
_archive_cache: TTLCache = TTLCache(maxsize=128, ttl=7 * 24 * 3600)


class WeatherDataError(RuntimeError):
    pass


class WeatherRateLimited(WeatherDataError):
    """Open-Meteo refused the request: the free per-address usage limit was reached."""


def _client() -> httpx.AsyncClient:
    """HTTP client for Open-Meteo (tests replace it with one on a mock transport)."""
    return httpx.AsyncClient(timeout=TIMEOUT)


def _key(*parts: Any) -> str:
    return "|".join(str(p) for p in parts)


def _reason(response: httpx.Response) -> str:
    """Open-Meteo's own explanation from an error response ({"error": true, "reason": "..."})."""
    try:
        body = response.json()
    except ValueError:
        return ""
    return str(body.get("reason") or "") if isinstance(body, dict) else ""


def _limit_kind(response: httpx.Response) -> str:
    """Which free-API limit was reached: 'minute', 'hour', 'day', or '' when Open-Meteo does not say."""
    reason = _reason(response).lower()
    for word, kind in (("minut", "minute"), ("hour", "hour"), ("daily", "day"), ("day", "day")):
        if word in reason:
            return kind
    return ""


_TRY_AGAIN = {
    "minute": "Please try again in a minute.",
    "hour": "Please try again later this hour.",
    "day": "Please try again later today.",
    "": "Please try again in a few minutes.",
}


def rate_limit_message(kind: str) -> str:
    which = f"its per-{kind} limit" if kind else "its usage limit"
    return (
        f"The free weather service (Open-Meteo) is refusing requests from this server for now ({which}, "
        f"shared with other apps on the same host). {_TRY_AGAIN.get(kind, _TRY_AGAIN[''])}"
    )


def _describe(exc: Exception) -> str:
    """Short reason for a failed call, without the request URL."""
    if isinstance(exc, httpx.HTTPStatusError):
        reason = _reason(exc.response)[:120]
        return f"HTTP {exc.response.status_code}" + (f": {reason}" if reason else "")
    if isinstance(exc, httpx.TimeoutException):
        return "timed out"
    if isinstance(exc, httpx.HTTPError):
        return "could not connect"
    return "unreadable response"


async def _get(client: httpx.AsyncClient, url: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """One Open-Meteo call. A per-minute refusal is retried once; any other refusal raises WeatherRateLimited."""
    for attempt in range(2):
        response = await client.get(url, params=params)
        if response.status_code == 429:
            kind = _limit_kind(response)
            if kind == "minute" and attempt == 0:
                await asyncio.sleep(MINUTE_LIMIT_RETRY_S)
                continue
            raise WeatherRateLimited(rate_limit_message(kind))
        response.raise_for_status()
        return response.json()
    raise WeatherRateLimited(rate_limit_message("minute"))


async def _saved(key: str) -> Optional[Tuple[Dict[str, Any], datetime]]:
    return await asyncio.to_thread(weather_store.load, key)


async def _save(key: str, kind: str, data: Dict[str, Any], keep_for: timedelta) -> None:
    await asyncio.to_thread(weather_store.save, key, kind, data, keep_for)


def _saved_note(fetched_at: datetime, rate_limited: bool) -> str:
    why = "the weather service is busy (free usage limit reached)" if rate_limited else "the weather service is not responding"
    return f"Showing the forecast saved at {fetched_at.astimezone(IST):%H:%M} IST, because {why}."


def source_label(data: Dict[str, Any]) -> str:
    """Model label, plus when the forecast was saved if a saved copy had to be used."""
    label = data.get("_model_label") or MODEL_LABELS.get(data.get("_model", ""), "Open-Meteo")
    if data.get("_stale_note") and data.get("_fetched_at"):
        saved = datetime.fromisoformat(data["_fetched_at"]).astimezone(IST)
        label += f" · forecast saved {saved:%H:%M} IST (weather service busy)"
    return label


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
    """Forecast API call. Tries ECMWF IFS 0.25°, then Open-Meteo best match; the model used is returned.

    `_fetched_at` (ISO, UTC) says when the data was downloaded; `_stale_note` is set when a saved
    forecast stands in for a refused or failed request."""
    lat, lon = round(latitude, 3), round(longitude, 3)
    cache_key = _key("f", lat, lon, ",".join(daily), ",".join(hourly), ",".join(current), past_days, forecast_days)
    if use_cache and cache_key in _forecast_cache:
        return _forecast_cache[cache_key]
    saved = await _saved(cache_key)
    now = datetime.now(timezone.utc)
    if use_cache and saved and now - saved[1] <= FORECAST_FRESH:
        data = {**saved[0], "_fetched_at": saved[1].isoformat()}
        _forecast_cache[cache_key] = data
        return data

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
    refused: Optional[WeatherRateLimited] = None
    async with _client() as client:
        for model in (PRIMARY_MODEL, "best_match"):
            query = dict(params)
            if model != "best_match":
                query["models"] = model
            try:
                data = await _get(client, FORECAST_URL, query)
            except WeatherRateLimited as exc:
                refused = exc
                logger.warning("Open-Meteo refused the forecast request (rate limit).")
                break  # the second model counts against the same limit
            except (httpx.HTTPError, ValueError) as exc:
                errors.append(f"{model}: {_describe(exc)}")
                logger.warning("Open-Meteo forecast (%s) failed: %s", model, _describe(exc))
                continue
            data["_model"] = model
            data["_model_label"] = MODEL_LABELS[model]
            await _save(cache_key, "forecast", data, timedelta(days=1))
            data = {**data, "_fetched_at": now.isoformat()}
            _forecast_cache[cache_key] = data
            return data

    # Refused or failed: a forecast saved earlier today, marked as such, is better than none
    if saved and now - saved[1] <= FORECAST_STALE_MAX and saved[1].astimezone(IST).date() == now.astimezone(IST).date():
        return {
            **saved[0],
            "_fetched_at": saved[1].isoformat(),
            "_stale_note": _saved_note(saved[1], rate_limited=refused is not None),
        }
    if refused is not None:
        raise refused
    raise WeatherDataError(f"Weather forecast unavailable ({'; '.join(errors)}). Please try again in a few minutes.")


async def fetch_archive_daily(
    latitude: float, longitude: float, start: date, end: date, daily: Sequence[str]
) -> Dict[str, Any]:
    """ERA5-based daily archive (about 5 days behind real time). Saved history is reused: a copy is
    refreshed after a day while the data is still preliminary, after a year otherwise, and used at
    any age when Open-Meteo refuses or fails."""
    lat, lon = round(latitude, 2), round(longitude, 2)
    cache_key = _key("a", lat, lon, start, end, ",".join(daily))
    if cache_key in _archive_cache:
        return _archive_cache[cache_key]
    keep_for = timedelta(days=1) if end >= date.today() - timedelta(days=ARCHIVE_RECENT_DAYS) else timedelta(days=365)
    saved = await _saved(cache_key)
    if saved and datetime.now(timezone.utc) - saved[1] <= keep_for:
        _archive_cache[cache_key] = saved[0]
        return saved[0]

    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": ",".join(daily),
        "timezone": TIMEZONE,
    }
    try:
        async with _client() as client:
            data = await _get(client, ARCHIVE_URL, params)
    except WeatherRateLimited:
        if saved:
            return saved[0]
        raise
    except (httpx.HTTPError, ValueError) as exc:
        if saved:
            return saved[0]
        raise WeatherDataError(f"Historical weather unavailable ({_describe(exc)}). Please try again in a few minutes.") from None
    await _save(cache_key, "archive", data, keep_for)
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
