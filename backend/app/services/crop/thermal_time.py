"""Growing degree days since sowing, compared with the 10-year normal for the same dates.

Crop development follows temperature more than calendar days. Typical stage schedules are in
days for a normal season, so days since sowing are converted to "temperature-adjusted days":

    adjusted days = days since sowing x (GDD this season / normal GDD for the same dates)

GDD per day = max(0, (min(Tmax, cap) + max(Tmin, base)) / 2 - base).
This season: ERA5 archive (about 5 days behind) plus the last days from the forecast service.
Normal: mean of the previous 10 full years of ERA5 at the same location, rounded to 0.1 degree (about 10 km;
ERA5-Land's grid) so nearby fields share one download. That download counts as about 260 calls against
Open-Meteo's free limit, and it is kept in the database for a year (open_meteo_client.py).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from app.services.open_meteo_client import WeatherDataError, daily_rows, fetch_archive_daily, fetch_forecast

ARCHIVE_LAG_DAYS = 6
NORMAL_YEARS = 10


def daily_gdd(tmax: Optional[float], tmin: Optional[float], base: float, cap: float) -> Optional[float]:
    if tmax is None or tmin is None:
        return None
    hi = min(float(tmax), cap)
    lo = max(float(tmin), base)
    return max(0.0, (hi + lo) / 2.0 - base)


async def season_temperatures(lat: float, lon: float, start: date, end: date) -> List[Dict[str, Any]]:
    """Daily Tmax/Tmin from start to end (inclusive): archive, then forecast-service past days."""
    rows: Dict[str, Dict[str, Any]] = {}
    archive_end = min(end, date.today() - timedelta(days=ARCHIVE_LAG_DAYS))
    if start <= archive_end:
        data = await fetch_archive_daily(lat, lon, start, archive_end, ("temperature_2m_max", "temperature_2m_min"))
        for row in daily_rows(data):
            rows[row["date"]] = row
    recent_start = max(start, archive_end + timedelta(days=1))
    if recent_start <= end:
        past_days = (date.today() - recent_start).days + 1
        data = await fetch_forecast(lat, lon, daily=("temperature_2m_max", "temperature_2m_min"), past_days=min(92, past_days), forecast_days=1)
        for row in daily_rows(data):
            if recent_start.isoformat() <= row["date"] <= end.isoformat() and row["date"] not in rows:
                rows[row["date"]] = row
    return [rows[k] for k in sorted(rows)]


async def normal_daily_gdd(lat: float, lon: float, base: float, cap: float, reference_year: int) -> Dict[str, float]:
    """Mean GDD per calendar day (MM-DD) over the NORMAL_YEARS full years before reference_year."""
    first = date(reference_year - NORMAL_YEARS, 1, 1)
    last = date(reference_year - 1, 12, 31)
    data = await fetch_archive_daily(round(lat, 1), round(lon, 1), first, last, ("temperature_2m_max", "temperature_2m_min"))
    sums: Dict[str, List[float]] = {}
    for row in daily_rows(data):
        value = daily_gdd(row.get("temperature_2m_max"), row.get("temperature_2m_min"), base, cap)
        if value is not None:
            sums.setdefault(row["date"][5:], []).append(value)
    return {md: sum(v) / len(v) for md, v in sums.items() if v}


async def thermal_days_since(lat: float, lon: float, sowing: date, today: date, base: float, cap: float) -> Dict[str, Any]:
    days = (today - sowing).days
    if days <= 0:
        return {"days": max(0, days), "adjusted_days": max(0, days), "gdd": 0.0, "gdd_normal": 0.0, "ratio": 1.0}
    temps = await season_temperatures(lat, lon, sowing + timedelta(days=1), today)
    gdd_values = [daily_gdd(r.get("temperature_2m_max"), r.get("temperature_2m_min"), base, cap) for r in temps]
    gdd_values = [v for v in gdd_values if v is not None]
    if len(gdd_values) < 0.9 * days:
        raise WeatherDataError(f"Temperature record incomplete ({len(gdd_values)} of {days} days).")
    normals = await normal_daily_gdd(lat, lon, base, cap, today.year)
    normal_total = 0.0
    day = sowing + timedelta(days=1)
    while day <= today:
        normal_total += normals.get(day.strftime("%m-%d"), normals.get("02-28", 0.0))
        day += timedelta(days=1)
    actual = sum(gdd_values) * days / len(gdd_values)
    ratio = actual / normal_total if normal_total > 0 else 1.0
    return {
        "days": days,
        "adjusted_days": round(days * ratio, 1),
        "gdd": round(actual, 1),
        "gdd_normal": round(normal_total, 1),
        "ratio": round(ratio, 3),
        "base_c": base,
    }
