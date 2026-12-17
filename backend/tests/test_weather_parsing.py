"""Weather parsing: missing values stay missing (never invented), real zeros stay zeros, nothing crashes."""
from datetime import datetime, timedelta, timezone

from app.services.weather_service import WeatherService

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 12, 16, 10, 20, tzinfo=IST)


def _payload(hours=80, et0=0.1, rain=0.0, nulls=False):
    start = datetime(2026, 12, 16, 0, 0)
    times = [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)]
    days = [(start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(10)]
    hourly = {
        "time": times,
        "temperature_2m": [None if nulls else 12.0] * hours,
        "relative_humidity_2m": [None if nulls else 70] * hours,
        "is_day": [1 if 7 <= int(t[11:13]) < 18 else 0 for t in times],
        "precipitation": [rain] * hours,
        "precipitation_probability": [0] * hours,
        "et0_fao_evapotranspiration": [et0] * hours,
        "weather_code": [0] * hours,
        "visibility": [None] * hours,
        "uv_index": [None] * hours,
        "soil_moisture_0_to_7cm": [None if nulls else 0.334] * hours,
    }
    daily = {
        "time": days,
        "temperature_2m_max": [None if nulls else 20.0] * 10,
        "temperature_2m_min": [None if nulls else 0.0] * 10,
        "precipitation_sum": [rain] * 10,
        "et0_fao_evapotranspiration": [None if nulls else 1.3] * 10,
        "weather_code": [0] * 10,
    }
    current = {"time": "2026-12-16T10:15", "temperature_2m": None if nulls else 0.0, "is_day": 1,
               "precipitation": 0.0, "weather_code": None if nulls else 0, "wind_speed_10m": 0.0,
               "wind_direction_10m": None}
    return {"current": current, "hourly": hourly, "daily": daily, "_model": "ecmwf_ifs025",
            "_model_label": "ECMWF IFS 0.25°"}


def _parse(payload):
    return WeatherService._normalize_payload(payload, 30.9, 75.85, 10.0, None, now=NOW)


def test_real_zeros_are_kept():
    out = _parse(_payload())
    assert out.current.temperature == 0.0
    assert out.current.precipitation == 0.0
    assert out.current.wind_speed == 0.0
    assert out.daily[0].temp_min == 0.0
    assert out.water_outlook.rain_48h_mm == 0.0


def test_missing_values_stay_missing():
    out = _parse(_payload(nulls=True))
    assert out.current.temperature is None
    assert out.current.condition is None
    assert out.current.wind_direction_cardinal is None
    assert out.daily[0].temp_max is None
    assert out.hourly[0].visibility_km is None
    assert out.hourly[0].uv_index is None
    assert out.agricultural.et0_today_mm is None
    assert out.agricultural.current_vpd_kpa is None
    assert all(level.moisture_m3m3 is None for level in out.agricultural.soil_moisture_levels)


def test_hourly_and_outlook_start_at_the_current_hour():
    out = _parse(_payload(et0=0.1))
    assert out.hourly[0].time == "2026-12-16T10:00"
    assert len(out.hourly) == 48
    assert out.water_outlook.hours_covered_48h == 48
    assert out.water_outlook.et0_48h_mm == 4.8
    assert out.water_outlook.balance_48h_mm == -4.8


def test_model_label_is_the_model_actually_used():
    out = _parse(_payload())
    assert out.metadata.primary_model == "ECMWF IFS 0.25°"
    assert out.metadata.model_note is None
    fallback = _payload()
    fallback["_model"], fallback["_model_label"] = "best_match", "Open-Meteo best match"
    out = _parse(fallback)
    assert out.metadata.primary_model == "Open-Meteo best match"
    # The model used stays in the metadata, but the page shows no fallback note (one plain forecast for the farmer)
    assert out.metadata.model_code == "best_match" and out.metadata.model_note is None


def test_empty_payload_does_not_crash():
    out = WeatherService._normalize_payload({}, 30.9, 75.85, 10.0, None, now=NOW)
    assert out.hourly == [] and out.daily == []
    assert out.current.temperature is None
