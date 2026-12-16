"""Weather page data from Open-Meteo (ECMWF IFS 0.25°, or Open-Meteo best match if ECMWF is down).

Rules: a value the model does not provide stays None (shown as "—"); real zeros stay zero;
the model label always names the model that actually answered. There is no irrigation advice
here: irrigation needs the crop, stage, soil and last irrigation (FAO-56, irrigation_service.py).
"""
import logging
import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from cachetools import TTLCache

from app.schemas.weather import (
    AgriculturalWeather,
    AtmosphericConditions,
    CurrentWeather,
    DailyForecastItem,
    HourlyForecastItem,
    LocationContext,
    ModelMetadata,
    SoilMoistureDepth,
    SoilTemperatureDepth,
    SolarConditions,
    TimelinePeriod,
    WaterOutlook,
    WeatherAlert,
    WeatherConditionInfo,
    WeatherResponse,
    WindConditions,
)
from app.services.open_meteo_client import MODEL_GRIDS, MODEL_LABELS, PRIMARY_MODEL, fetch_forecast

logger = logging.getLogger("agrisense.weather_service")

# Parsed responses: 15 minutes, keyed by rounded coordinates
_weather_cache = TTLCache(maxsize=500, ttl=900)

IST_TZ = timezone(timedelta(hours=5, minutes=30))
FORECAST_DAYS = 10
HOURLY_WINDOW = 48

CURRENT_VARS = [
    "temperature_2m", "relative_humidity_2m", "apparent_temperature", "is_day", "precipitation", "rain",
    "showers", "snowfall", "weather_code", "cloud_cover", "pressure_msl", "surface_pressure",
    "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m",
]
HOURLY_VARS = [
    "temperature_2m", "relative_humidity_2m", "dew_point_2m", "apparent_temperature", "is_day",
    "precipitation_probability", "precipitation", "rain", "showers", "snowfall", "weather_code",
    "pressure_msl", "surface_pressure", "cloud_cover", "visibility", "et0_fao_evapotranspiration",
    "vapour_pressure_deficit", "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m",
    # The models' own soil layers (Open-Meteo's 0-1/1-3/3-9 cm values repeat the 0-7 cm layer)
    "soil_temperature_0cm", "soil_temperature_0_to_7cm", "soil_temperature_7_to_28cm", "soil_temperature_28_to_100cm",
    "soil_moisture_0_to_7cm", "soil_moisture_7_to_28cm", "soil_moisture_28_to_100cm",
    "shortwave_radiation", "direct_radiation", "diffuse_radiation", "uv_index",
]
DAILY_VARS = [
    "weather_code", "temperature_2m_max", "temperature_2m_min", "apparent_temperature_max",
    "apparent_temperature_min", "sunrise", "sunset", "daylight_duration", "sunshine_duration",
    "uv_index_max", "precipitation_sum", "rain_sum", "showers_sum", "snowfall_sum", "precipitation_hours",
    "precipitation_probability_max", "wind_speed_10m_max", "wind_gusts_10m_max",
    "wind_direction_10m_dominant", "shortwave_radiation_sum", "et0_fao_evapotranspiration",
]


# --------------------------------------------------------------------------- helpers
def _at(values: Optional[Sequence[Any]], i: int) -> Any:
    if not values or i < 0 or i >= len(values):
        return None
    return values[i]


def _num(value: Any, digits: int = 1) -> Optional[float]:
    if value is None:
        return None
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _sum_complete(values: Sequence[Any], digits: int = 1) -> Optional[float]:
    """Sum only when every value is present: a partial sum would understate the total."""
    if not values or any(v is None for v in values):
        return None
    return round(sum(float(v) for v in values), digits)


def _get_cardinal_direction(degrees: Optional[float]) -> Optional[str]:
    if degrees is None:
        return None
    cardinals = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    return cardinals[int((float(degrees) / 22.5) + 0.5) % 16]


def _get_beaufort_description(speed_kmh: Optional[float]) -> Optional[str]:
    if speed_kmh is None:
        return None
    for limit, label in (
        (2, "Calm"), (6, "Light air"), (12, "Light breeze"), (20, "Gentle breeze"), (29, "Moderate breeze"),
        (39, "Fresh breeze"), (50, "Strong breeze"), (62, "Near gale"), (75, "Gale"),
    ):
        if speed_kmh < limit:
            return label
    return "Strong gale or storm"


_WMO: Dict[int, Tuple[str, str, str, str]] = {
    # code: (label, description, day icon, night icon)
    0: ("Clear sky", "Clear sky", "sunny", "clear_night"),
    1: ("Mainly clear", "Mainly clear sky", "mostly_sunny", "clear_night"),
    2: ("Partly cloudy", "Partly cloudy", "partly_cloudy", "partly_cloudy_night"),
    3: ("Overcast", "Overcast sky", "cloudy", "cloudy"),
    45: ("Fog", "Fog", "fog", "fog"),
    48: ("Rime fog", "Depositing rime fog", "fog", "fog"),
    51: ("Light drizzle", "Light drizzle", "drizzle", "drizzle"),
    53: ("Drizzle", "Moderate drizzle", "drizzle", "drizzle"),
    55: ("Dense drizzle", "Dense drizzle", "drizzle", "drizzle"),
    56: ("Light freezing drizzle", "Light freezing drizzle", "drizzle", "drizzle"),
    57: ("Freezing drizzle", "Dense freezing drizzle", "drizzle", "drizzle"),
    61: ("Light rain", "Slight rain", "rain", "rain"),
    63: ("Rain", "Moderate rain", "rain", "rain"),
    65: ("Heavy rain", "Heavy rain", "heavy_rain", "heavy_rain"),
    66: ("Light freezing rain", "Light freezing rain", "rain", "rain"),
    67: ("Freezing rain", "Heavy freezing rain", "heavy_rain", "heavy_rain"),
    71: ("Light snow", "Slight snowfall", "snow", "snow"),
    73: ("Snow", "Moderate snowfall", "snow", "snow"),
    75: ("Heavy snow", "Heavy snowfall", "snow", "snow"),
    77: ("Snow grains", "Snow grains", "snow", "snow"),
    80: ("Light showers", "Slight rain showers", "rain", "rain"),
    81: ("Showers", "Moderate rain showers", "rain", "rain"),
    82: ("Violent showers", "Violent rain showers", "heavy_rain", "heavy_rain"),
    85: ("Light snow showers", "Slight snow showers", "snow", "snow"),
    86: ("Snow showers", "Heavy snow showers", "snow", "snow"),
    95: ("Thunderstorm", "Thunderstorm", "thunderstorm", "thunderstorm"),
    96: ("Thunderstorm, slight hail", "Thunderstorm with slight hail", "thunderstorm", "thunderstorm"),
    99: ("Thunderstorm, heavy hail", "Thunderstorm with heavy hail", "thunderstorm", "thunderstorm"),
}


def _decode_wmo_code(code: Optional[int], is_day: Optional[bool] = True) -> Optional[WeatherConditionInfo]:
    """WMO weather interpretation code -> label and icon. Unknown codes are named as such."""
    if code is None:
        return None
    day = True if is_day is None else bool(is_day)
    if code in _WMO:
        label, desc, day_icon, night_icon = _WMO[code]
        icon = day_icon if day else night_icon
    else:
        label, desc, icon = f"Weather code {code}", f"Unrecognised WMO weather code {code}", "cloudy"
    return WeatherConditionInfo(code=code, label=label, description=desc, icon_type=icon, is_day=day)


def _calculate_vpd_kpa(temp_c: Optional[float], rh_percent: Optional[float]) -> Optional[float]:
    """Vapour pressure deficit (kPa) with the FAO-56 Tetens equation; None if an input is missing."""
    if temp_c is None or rh_percent is None:
        return None
    es = 0.6108 * math.exp((17.27 * temp_c) / (temp_c + 237.3))
    ea = es * (max(0.0, min(100.0, rh_percent)) / 100.0)
    return round(max(0.0, es - ea), 2)


def _vpd_status(vpd_kpa: Optional[float]) -> Tuple[Optional[str], Optional[str]]:
    if vpd_kpa is None:
        return None, None
    if vpd_kpa < 0.4:
        return "Low", "Humid air: crops lose little water, but leaves stay wet longer, which favours fungal diseases."
    if vpd_kpa <= 1.2:
        return "Moderate", "Normal drying power of the air for crop growth."
    if vpd_kpa <= 2.0:
        return "High", "Dry air: crops lose water quickly and soil water is used faster."
    return "Very high", "Very dry air: crops on dry soil may close their stomata and slow growth during the afternoon."


def _hour_label(t: str) -> str:
    return t.split("T")[1][:5] if "T" in t else t


# --------------------------------------------------------------------------- service
class WeatherService:
    @staticmethod
    async def get_forecast(
        latitude: float,
        longitude: float,
        location_meta: Optional[Dict[str, Any]] = None,
        force_refresh: bool = False,
    ) -> WeatherResponse:
        cache_key = f"{round(latitude, 4)}_{round(longitude, 4)}"
        if not force_refresh and cache_key in _weather_cache:
            cached: WeatherResponse = _weather_cache[cache_key]
            # A copy with this request's location: the cached object must not carry another request's field details
            return cached.model_copy(update={
                "location": WeatherService._build_location_context(latitude, longitude, location_meta),
                "metadata": cached.metadata.model_copy(update={"cached": True}),
            })

        started = time.perf_counter()
        raw = await fetch_forecast(
            latitude, longitude,
            current=CURRENT_VARS, hourly=HOURLY_VARS, daily=DAILY_VARS,
            forecast_days=FORECAST_DAYS, use_cache=not force_refresh,
        )
        fetch_ms = round((time.perf_counter() - started) * 1000, 1)
        parsed = WeatherService._normalize_payload(raw, latitude, longitude, fetch_ms, location_meta)
        if not raw.get("_stale_note"):  # a saved stand-in is not kept, so the next visit asks Open-Meteo again
            _weather_cache[cache_key] = parsed
        return parsed

    @staticmethod
    def _build_location_context(latitude: float, longitude: float, meta: Optional[Dict[str, Any]]) -> LocationContext:
        meta = meta or {}
        return LocationContext(
            field_id=str(meta.get("field_id") or meta.get("id") or "") or None,
            field_name=meta.get("name") or meta.get("field_name") or None,
            village=meta.get("village") or None,
            tehsil=meta.get("tehsil") or meta.get("block") or None,
            district=meta.get("district") or None,
            state=meta.get("state") or None,
            country=meta.get("country") or None,
            area_hectares=meta.get("area_hectares"),
            area_acres=meta.get("area_acres"),
            latitude=latitude,
            longitude=longitude,
        )

    @staticmethod
    def _normalize_payload(
        data: Dict[str, Any],
        latitude: float,
        longitude: float,
        fetch_ms: float,
        location_meta: Optional[Dict[str, Any]] = None,
        now: Optional[datetime] = None,
    ) -> WeatherResponse:
        cur = data.get("current") or {}
        hr = data.get("hourly") or {}
        dl = data.get("daily") or {}
        now_dt = (now or datetime.now(IST_TZ)).astimezone(IST_TZ)
        model = data.get("_model") or PRIMARY_MODEL
        # When the forecast was downloaded: earlier than now if it came from the saved copy
        try:
            fetched_dt = datetime.fromisoformat(data["_fetched_at"]).astimezone(IST_TZ) if data.get("_fetched_at") else now_dt
        except (TypeError, ValueError):
            fetched_dt = now_dt
        notes = [data.get("_stale_note")]
        if model != PRIMARY_MODEL:
            notes.append("ECMWF IFS was unavailable; this forecast comes from Open-Meteo's best-match models.")

        metadata = ModelMetadata(
            model_code=model,
            primary_model=data.get("_model_label") or MODEL_LABELS.get(model, model),
            grid_resolution=MODEL_GRIDS.get(model, "unknown"),
            model_note=" ".join(n for n in notes if n) or None,
            elevation_m=data.get("elevation"),
            latitude=data.get("latitude", latitude),
            longitude=data.get("longitude", longitude),
            timezone=data.get("timezone", "Asia/Kolkata"),
            timezone_abbreviation=data.get("timezone_abbreviation", "IST"),
            generation_time_ms=data.get("generationtime_ms", fetch_ms),
            cached=False,
            fetched_at_ist=fetched_dt.strftime("%Y-%m-%d %H:%M:%S IST"),
        )

        # ---------------- daily
        daily: List[DailyForecastItem] = []
        for i, day in enumerate(dl.get("time") or []):
            try:
                d_obj = datetime.strptime(day, "%Y-%m-%d")
                day_name, fmt_date = d_obj.strftime("%A"), d_obj.strftime("%d %b %Y")
            except ValueError:
                day_name, fmt_date = day, day
            code = _int(_at(dl.get("weather_code"), i))
            wdir = _at(dl.get("wind_direction_10m_dominant"), i)
            daylight = _at(dl.get("daylight_duration"), i)
            sunshine = _at(dl.get("sunshine_duration"), i)
            daily.append(DailyForecastItem(
                date=day,
                day_name=day_name,
                formatted_date=fmt_date,
                weather_code=code,
                condition=_decode_wmo_code(code, True),
                temp_max=_num(_at(dl.get("temperature_2m_max"), i)),
                temp_min=_num(_at(dl.get("temperature_2m_min"), i)),
                apparent_temp_max=_num(_at(dl.get("apparent_temperature_max"), i)),
                apparent_temp_min=_num(_at(dl.get("apparent_temperature_min"), i)),
                sunrise=_at(dl.get("sunrise"), i),
                sunset=_at(dl.get("sunset"), i),
                daylight_duration_hours=_num(daylight / 3600.0) if daylight is not None else None,
                sunshine_duration_hours=_num(sunshine / 3600.0) if sunshine is not None else None,
                uv_index_max=_num(_at(dl.get("uv_index_max"), i)),
                precipitation_sum=_num(_at(dl.get("precipitation_sum"), i)),
                rain_sum=_num(_at(dl.get("rain_sum"), i)),
                showers_sum=_num(_at(dl.get("showers_sum"), i)),
                snowfall_sum=_num(_at(dl.get("snowfall_sum"), i)),
                precipitation_hours=_num(_at(dl.get("precipitation_hours"), i)),
                precipitation_probability_max=_int(_at(dl.get("precipitation_probability_max"), i)),
                wind_speed_max=_num(_at(dl.get("wind_speed_10m_max"), i)),
                wind_gusts_max=_num(_at(dl.get("wind_gusts_10m_max"), i)),
                wind_direction_dominant=_int(wdir),
                wind_direction_cardinal=_get_cardinal_direction(wdir),
                et0_fao_sum=_num(_at(dl.get("et0_fao_evapotranspiration"), i), 2),
                shortwave_radiation_sum=_num(_at(dl.get("shortwave_radiation_sum"), i)),
            ))
        today = daily[0] if daily else None

        # ---------------- hourly: the next 48 hours from the current hour
        h_times: List[str] = hr.get("time") or []
        now_prefix = now_dt.strftime("%Y-%m-%dT%H:00")
        start = next((i for i, t in enumerate(h_times) if t >= now_prefix), len(h_times))
        cur_idx = start if start < len(h_times) else None

        def hv(name: str, i: int) -> Any:
            return _at(hr.get(name), i)

        hourly: List[HourlyForecastItem] = []
        for i in range(start, min(len(h_times), start + HOURLY_WINDOW)):
            code = _int(hv("weather_code", i))
            is_day_raw = hv("is_day", i)
            is_day = bool(is_day_raw) if is_day_raw is not None else None
            wdir = hv("wind_direction_10m", i)
            temp, rh = hv("temperature_2m", i), hv("relative_humidity_2m", i)
            vpd = hv("vapour_pressure_deficit", i)
            vis = hv("visibility", i)
            hourly.append(HourlyForecastItem(
                time=h_times[i],
                hour_label=_hour_label(h_times[i]),
                is_day=is_day,
                temperature=_num(temp),
                apparent_temperature=_num(hv("apparent_temperature", i)),
                relative_humidity=_int(rh),
                dew_point=_num(hv("dew_point_2m", i)),
                precipitation_probability=_int(hv("precipitation_probability", i)),
                precipitation=_num(hv("precipitation", i)),
                rain=_num(hv("rain", i)),
                showers=_num(hv("showers", i)),
                snowfall=_num(hv("snowfall", i)),
                weather_code=code,
                condition=_decode_wmo_code(code, is_day),
                pressure_msl=_num(hv("pressure_msl", i)),
                surface_pressure=_num(hv("surface_pressure", i)),
                cloud_cover=_int(hv("cloud_cover", i)),
                visibility_km=_num(vis / 1000.0) if vis is not None else None,
                et0=_num(hv("et0_fao_evapotranspiration", i), 2),
                vpd_kpa=_num(vpd, 2) if vpd is not None else _calculate_vpd_kpa(temp, rh),
                wind_speed=_num(hv("wind_speed_10m", i)),
                wind_direction=_int(wdir),
                wind_direction_cardinal=_get_cardinal_direction(wdir),
                wind_gusts=_num(hv("wind_gusts_10m", i)),
                uv_index=_num(hv("uv_index", i)),
                direct_radiation=_num(hv("direct_radiation", i)),
                shortwave_radiation=_num(hv("shortwave_radiation", i)),
                soil_moisture_surface=_num(hv("soil_moisture_0_to_7cm", i), 3),
                soil_temperature_surface=_num(hv("soil_temperature_0cm", i)),
            ))

        # ---------------- current
        cur_code = _int(cur.get("weather_code"))
        cur_is_day = bool(cur["is_day"]) if cur.get("is_day") is not None else None
        cur_temp = _num(cur.get("temperature_2m"))
        cur_rh = _num(cur.get("relative_humidity_2m"))
        cur_wdir = cur.get("wind_direction_10m")
        cur_wspeed = _num(cur.get("wind_speed_10m"))
        cur_wgust = _num(cur.get("wind_gusts_10m"))
        cur_dew = _num(hv("dew_point_2m", cur_idx)) if cur_idx is not None else None
        current = CurrentWeather(
            time=cur.get("time"),
            temperature=cur_temp,
            apparent_temperature=_num(cur.get("apparent_temperature")),
            is_day=cur_is_day,
            relative_humidity=cur_rh,
            dew_point=cur_dew,
            precipitation=_num(cur.get("precipitation")),
            rain=_num(cur.get("rain")),
            showers=_num(cur.get("showers")),
            snowfall=_num(cur.get("snowfall")),
            cloud_cover=_int(cur.get("cloud_cover")),
            pressure_msl=_num(cur.get("pressure_msl")),
            surface_pressure=_num(cur.get("surface_pressure")),
            wind_speed=cur_wspeed,
            wind_direction=_int(cur_wdir),
            wind_direction_cardinal=_get_cardinal_direction(cur_wdir),
            wind_gusts=cur_wgust,
            weather_code=cur_code,
            condition=_decode_wmo_code(cur_code, cur_is_day),
            temp_max_today=today.temp_max if today else None,
            temp_min_today=today.temp_min if today else None,
            precipitation_probability=today.precipitation_probability_max if today else None,
        )

        # ---------------- agricultural
        def at_cur(name: str, digits: int = 1) -> Optional[float]:
            return _num(hv(name, cur_idx), digits) if cur_idx is not None else None

        soil_moisture = [
            SoilMoistureDepth(depth_label="0–7 cm", depth_code="0-7cm", moisture_m3m3=at_cur("soil_moisture_0_to_7cm", 3)),
            SoilMoistureDepth(depth_label="7–28 cm", depth_code="7-28cm", moisture_m3m3=at_cur("soil_moisture_7_to_28cm", 3)),
            SoilMoistureDepth(depth_label="28–100 cm", depth_code="28-100cm", moisture_m3m3=at_cur("soil_moisture_28_to_100cm", 3)),
        ]
        soil_temps = [
            SoilTemperatureDepth(depth_label="Surface (0 cm)", temperature_c=at_cur("soil_temperature_0cm")),
            SoilTemperatureDepth(depth_label="0–7 cm", temperature_c=at_cur("soil_temperature_0_to_7cm")),
            SoilTemperatureDepth(depth_label="7–28 cm", temperature_c=at_cur("soil_temperature_7_to_28cm")),
            SoilTemperatureDepth(depth_label="28–100 cm", temperature_c=at_cur("soil_temperature_28_to_100cm")),
        ]
        et0_today = today.et0_fao_sum if today else None
        week = daily[:7]
        et0_week = _sum_complete([d.et0_fao_sum for d in week]) if len(week) == 7 else None
        if et0_today is None:
            et0_interp = None
        elif et0_today < 2.0:
            et0_interp = "Low evaporative demand today."
        elif et0_today < 5.0:
            et0_interp = "Moderate evaporative demand today."
        elif et0_today < 7.5:
            et0_interp = "High evaporative demand today."
        else:
            et0_interp = "Very high evaporative demand today."

        cur_vpd = at_cur("vapour_pressure_deficit", 2)
        if cur_vpd is None:
            cur_vpd = _calculate_vpd_kpa(cur_temp, cur_rh)
        vpd_status, vpd_expl = _vpd_status(cur_vpd)

        agricultural = AgriculturalWeather(
            et0_today_mm=et0_today,
            et0_weekly_total_mm=et0_week,
            et0_interpretation=et0_interp,
            et0_trend=[{"date": d.formatted_date[:6], "day": d.day_name[:3], "et0": d.et0_fao_sum, "rain": d.precipitation_sum} for d in week],
            soil_moisture_levels=soil_moisture,
            soil_moisture_note=(
                f"Model estimate ({metadata.primary_model}), averaged over a grid cell of {metadata.grid_resolution}. "
                "It does not include irrigation and is not a measurement of your field."
            ),
            soil_temperatures=soil_temps,
            current_vpd_kpa=cur_vpd,
            vpd_status=vpd_status,
            vpd_explanation=vpd_expl,
            vpd_trend=[{"time": h.hour_label, "vpd": h.vpd_kpa, "temp": h.temperature} for h in hourly[:24]],
        )

        # ---------------- weather-only water outlook (next 48 / 72 hours from now)
        def window(name: str, hours: int) -> List[Any]:
            if cur_idx is None:
                return []
            return [hv(name, i) for i in range(cur_idx, min(len(h_times), cur_idx + hours))]

        rain48, rain72 = window("precipitation", 48), window("precipitation", 72)
        et48, et72 = window("et0_fao_evapotranspiration", 48), window("et0_fao_evapotranspiration", 72)
        rain_48h, rain_72h = _sum_complete(rain48), _sum_complete(rain72)
        et0_48h, et0_72h = _sum_complete(et48), _sum_complete(et72)
        probs48 = [p for p in window("precipitation_probability", 48) if p is not None]
        rain_prob_48h = _int(max(probs48)) if probs48 else None
        rain_7d = _sum_complete([d.precipitation_sum for d in week]) if len(week) == 7 else None
        dry_days = sum(1 for d in week if d.precipitation_sum is not None and d.precipitation_sum < 1.0) if len(week) == 7 and all(d.precipitation_sum is not None for d in week) else None

        def balance(rain: Optional[float], et0: Optional[float]) -> Optional[float]:
            return round(rain - et0, 1) if rain is not None and et0 is not None else None

        if rain_48h is None or et0_48h is None:
            headline = "Rain and evaporation totals for the next 48 hours are not available."
        elif rain_48h < 1.0:
            headline = f"Little or no rain in the next 48 hours ({rain_48h:.1f} mm); reference evaporation is {et0_48h:.1f} mm."
        else:
            headline = f"About {rain_48h:.0f} mm of rain in the next 48 hours against {et0_48h:.1f} mm of reference evaporation."

        water_outlook = WaterOutlook(
            hours_covered_48h=len(rain48),
            hours_covered_72h=len(rain72),
            rain_48h_mm=rain_48h,
            rain_72h_mm=rain_72h,
            et0_48h_mm=et0_48h,
            et0_72h_mm=et0_72h,
            balance_48h_mm=balance(rain_48h, et0_48h),
            balance_72h_mm=balance(rain_72h, et0_72h),
            rain_probability_max_48h=rain_prob_48h,
            rain_7d_mm=rain_7d,
            et0_7d_mm=et0_week,
            dry_days_7d=dry_days,
            headline=headline,
        )

        # ---------------- alerts (thresholds on the next 24 forecast hours)
        alerts = WeatherService._build_alerts(hourly[:24], cur_vpd, cur_rh, cur_temp, dry_days, rain_7d)

        # ---------------- solar
        sunrise = today.sunrise if today else None
        sunset = today.sunset if today else None
        sun_pos = None
        if sunrise and sunset:
            try:
                rise, set_ = datetime.fromisoformat(sunrise), datetime.fromisoformat(sunset)
                total = (set_ - rise).total_seconds()
                if total > 0:
                    sun_pos = round(max(0.0, min(100.0, (now_dt.replace(tzinfo=None) - rise).total_seconds() / total * 100)), 1)
            except ValueError:
                sun_pos = None
        solar = SolarConditions(
            sunrise=_hour_label(sunrise) if sunrise else None,
            sunset=_hour_label(sunset) if sunset else None,
            daylight_duration_hours=today.daylight_duration_hours if today else None,
            sunshine_duration_hours=today.sunshine_duration_hours if today else None,
            uv_index_current=at_cur("uv_index"),
            uv_index_max=today.uv_index_max if today else None,
            direct_radiation_wm2=at_cur("direct_radiation"),
            shortwave_radiation_wm2=at_cur("shortwave_radiation"),
            diffuse_radiation_wm2=at_cur("diffuse_radiation"),
            sun_position_percent=sun_pos,
            is_day=cur_is_day,
        )

        wind = WindConditions(
            speed_kmh=cur_wspeed,
            direction_degrees=_int(cur_wdir),
            cardinal_direction=_get_cardinal_direction(cur_wdir),
            gusts_kmh=cur_wgust,
            wind_scale_description=_get_beaufort_description(cur_wspeed),
            hourly_trend=[{"time": h.hour_label, "speed": h.wind_speed, "gusts": h.wind_gusts, "direction": h.wind_direction} for h in hourly[:24]],
        )

        atmospheric = AtmosphericConditions(
            relative_humidity_percent=cur_rh,
            dew_point_c=cur_dew,
            apparent_temperature_c=current.apparent_temperature,
            surface_pressure_hpa=current.surface_pressure,
            sea_level_pressure_hpa=current.pressure_msl,
            cloud_cover_percent=current.cloud_cover,
            visibility_km=hourly[0].visibility_km if hourly else None,
            vpd_kpa=cur_vpd,
            vpd_status=vpd_status,
        )

        timeline = WeatherService._build_timeline(hr, today.date if today else now_dt.strftime("%Y-%m-%d"))
        summary = WeatherService._generate_natural_summary(current, today, et0_today, cur_vpd, len(alerts))

        return WeatherResponse(
            location=WeatherService._build_location_context(latitude, longitude, location_meta),
            metadata=metadata,
            today_summary=summary,
            current=current,
            timeline=timeline,
            hourly=hourly,
            daily=daily,
            agricultural=agricultural,
            water_outlook=water_outlook,
            alerts=alerts,
            solar=solar,
            wind=wind,
            atmospheric=atmospheric,
        )

    @staticmethod
    def _build_alerts(
        next24: List[HourlyForecastItem],
        cur_vpd: Optional[float],
        cur_rh: Optional[float],
        cur_temp: Optional[float],
        dry_days: Optional[int],
        rain_7d: Optional[float],
    ) -> List[WeatherAlert]:
        alerts: List[WeatherAlert] = []
        precip = [h.precipitation for h in next24 if h.precipitation is not None]
        total_24h = round(sum(precip), 1) if precip else None
        max_hourly = max(precip, default=None)
        if total_24h is not None and (total_24h >= 35.0 or (max_hourly or 0) >= 15.0):
            alerts.append(WeatherAlert(
                id="alert_heavy_rain", severity="warning", category="rainfall", title="Heavy rain expected",
                message=f"About {total_24h} mm of rain in the next 24 hours, up to {max_hourly} mm in one hour.",
                recommendation="Keep field drains open and postpone irrigation, spraying and fertiliser application.",
                time_window="Next 24 hours",
            ))
        elif total_24h is not None and total_24h >= 15.0:
            alerts.append(WeatherAlert(
                id="alert_mod_rain", severity="caution", category="rainfall", title="Moderate rain expected",
                message=f"About {total_24h} mm of rain in the next 24 hours.",
                recommendation="Postpone irrigation, spraying and fertiliser application until after the rain.",
                time_window="Next 24 hours",
            ))

        storm_hours = [h.hour_label for h in next24 if h.weather_code in (95, 96, 99)]
        if storm_hours:
            alerts.append(WeatherAlert(
                id="alert_thunderstorm", severity="warning", category="storm", title="Thunderstorm forecast",
                message=f"Thunderstorm conditions forecast from about {storm_hours[0]}.",
                recommendation="Avoid open-field work during the storm and secure loose equipment.",
                time_window="Next 24 hours",
            ))

        gusts = [h.wind_gusts for h in next24 if h.wind_gusts is not None]
        speeds = [h.wind_speed for h in next24 if h.wind_speed is not None]
        max_gust, max_wind = max(gusts, default=None), max(speeds, default=None)
        if (max_gust is not None and max_gust >= 45.0) or (max_wind is not None and max_wind >= 32.0):
            alerts.append(WeatherAlert(
                id="alert_high_wind", severity="caution", category="wind", title="Strong wind forecast",
                message=f"Wind up to {max_wind} km/h with gusts up to {max_gust} km/h. Tall crops can lodge, especially after irrigation or rain.",
                recommendation="Avoid spraying (drift) and avoid irrigating tall crops just before the wind.",
                time_window="Next 24 hours",
            ))

        temps = [h.temperature for h in next24 if h.temperature is not None]
        if temps:
            t_max, t_min = max(temps), min(temps)
            if t_max >= 40.0:
                alerts.append(WeatherAlert(
                    id="alert_extreme_heat", severity="warning", category="temperature", title="Very hot weather",
                    message=f"Temperature up to {t_max}°C in the next 24 hours.",
                    recommendation="Keep crops well watered; irrigate in the evening or early morning.",
                    time_window="Next 24 hours",
                ))
            elif t_min <= 4.0:
                alerts.append(WeatherAlert(
                    id="alert_frost", severity="warning" if t_min <= 2.0 else "caution", category="temperature",
                    title="Frost risk" if t_min <= 2.0 else "Cold night",
                    message=f"Air temperature down to {t_min}°C (at 2 m). Ground frost is possible when air temperature falls near 2°C or below on clear, calm nights.",
                    recommendation="A light irrigation before a frost night helps protect sensitive crops such as potato and mustard.",
                    time_window="Night and early morning",
                ))

        if cur_vpd is not None and cur_vpd >= 2.0:
            alerts.append(WeatherAlert(
                id="alert_vpd_high", severity="advisory", category="vpd", title="Very dry air",
                message=f"Vapour pressure deficit is {cur_vpd} kPa: crops lose water quickly.",
                recommendation="Check that crops on light soils have enough water.",
                time_window="Now",
            ))
        elif cur_rh is not None and cur_temp is not None and cur_rh >= 88.0 and cur_temp >= 22.0:
            alerts.append(WeatherAlert(
                id="alert_humidity_fungal", severity="advisory", category="humidity", title="Warm and humid",
                message=f"Humidity {cur_rh}% at {cur_temp}°C favours fungal leaf diseases.",
                recommendation="Scout crops for early signs of blast, blight or mildew.",
                time_window="Now",
            ))

        if dry_days is not None and rain_7d is not None and dry_days >= 6 and rain_7d < 1.0:
            alerts.append(WeatherAlert(
                id="alert_extended_dry", severity="advisory", category="drought", title="Dry week ahead",
                message=f"{dry_days} of the next 7 days have under 1 mm of rain; {rain_7d} mm in total.",
                recommendation="Rain will not meet crop water needs this week; plan irrigation from your field's water balance.",
                time_window="Next 7 days",
            ))
        return alerts

    @staticmethod
    def _build_timeline(hourly_raw: Dict[str, Any], date_str: str) -> List[TimelinePeriod]:
        """Today's Morning (06-12), Afternoon (12-17), Evening (17-21) and Night (21-06 next day),
        from every hour in each period (not samples), using the model's is_day flag."""
        times: List[str] = hourly_raw.get("time") or []
        try:
            next_day = (datetime.strptime(date_str, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
        except ValueError:
            return []
        ranges = [
            ("Morning", "06:00 – 12:00", [(date_str, h) for h in range(6, 12)]),
            ("Afternoon", "12:00 – 17:00", [(date_str, h) for h in range(12, 17)]),
            ("Evening", "17:00 – 21:00", [(date_str, h) for h in range(17, 21)]),
            ("Night", "21:00 – 06:00", [(date_str, h) for h in range(21, 24)] + [(next_day, h) for h in range(0, 6)]),
        ]
        index = {t: i for i, t in enumerate(times)}

        def vals(name: str, idxs: List[int]) -> List[float]:
            return [v for v in (_at(hourly_raw.get(name), i) for i in idxs) if v is not None]

        periods: List[TimelinePeriod] = []
        for name, label, hours in ranges:
            idxs = [index[f"{d}T{h:02d}:00"] for d, h in hours if f"{d}T{h:02d}:00" in index]
            if not idxs:
                continue
            temps, rhs, winds = vals("temperature_2m", idxs), vals("relative_humidity_2m", idxs), vals("wind_speed_10m", idxs)
            probs, rain, codes = vals("precipitation_probability", idxs), vals("precipitation", idxs), vals("weather_code", idxs)
            day_flags = vals("is_day", idxs)
            is_day = (sum(day_flags) / len(day_flags) >= 0.5) if day_flags else None
            # Most significant weather in the period: WMO codes rise with severity
            rep_code = _int(max(codes)) if codes else None
            periods.append(TimelinePeriod(
                period=name,
                time_range=label,
                temperature=_num(sum(temps) / len(temps)) if temps else None,
                condition=_decode_wmo_code(rep_code, is_day),
                precipitation_probability=_int(max(probs)) if probs else None,
                rain_mm=_num(sum(rain)) if len(rain) == len(idxs) else None,
                relative_humidity=_int(sum(rhs) / len(rhs)) if rhs else None,
                wind_speed=_num(sum(winds) / len(winds)) if winds else None,
            ))
        return periods

    @staticmethod
    def _generate_natural_summary(
        current: CurrentWeather,
        today: Optional[DailyForecastItem],
        et0_today: Optional[float],
        cur_vpd: Optional[float],
        alerts_count: int,
    ) -> str:
        sentences: List[str] = []
        cond = current.condition.label.lower() if current.condition else None
        tmax = today.temp_max if today else None
        tmin = today.temp_min if today else None
        if tmax is not None and tmin is not None:
            lead = f"{cond.capitalize()} now. " if cond else ""
            sentences.append(f"{lead}Today's temperature ranges from {tmin}°C to {tmax}°C.")
        elif cond:
            sentences.append(f"{cond.capitalize()} now.")

        prob = today.precipitation_probability_max if today else None
        rain = today.precipitation_sum if today else None
        if rain is not None and rain >= 1.0:
            chance = f" ({prob}% chance)" if prob is not None else ""
            sentences.append(f"About {rain} mm of rain is forecast today{chance}.")
        elif prob is not None and prob >= 30:
            sentences.append(f"There is a {prob}% chance of some rain today.")
        elif rain is not None:
            sentences.append("No significant rain is forecast today.")

        if et0_today is not None:
            vpd_text = f" and the air's drying power (VPD) is {cur_vpd} kPa" if cur_vpd is not None else ""
            sentences.append(f"Reference evaporation (ET₀) is {et0_today} mm today{vpd_text}.")

        if current.wind_speed is not None and current.wind_speed >= 25.0:
            gust = f", gusting to {current.wind_gusts} km/h" if current.wind_gusts is not None else ""
            sentences.append(f"Wind is {current.wind_speed} km/h from the {current.wind_direction_cardinal or '—'}{gust}; avoid spraying.")
        if alerts_count:
            sentences.append(f"{alerts_count} weather alert{'s' if alerts_count != 1 else ''} for this location.")
        return " ".join(sentences) if sentences else "Weather summary not available."
