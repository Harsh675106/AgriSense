"""Build backend/data/weather_observations.csv from the cached NASA POWER downloads.

One row per district point per day. Values are NASA POWER reanalysis / satellite-derived estimates
(not station measurements, not forecasts). reference_et_mm is computed here with FAO-56 Penman-Monteith
from the same day's POWER values. Actual evapotranspiration is not provided by these sources and is left
empty. Days before the current calendar year are `historical`; this year's days are `current_year`.

Run after fetch_nasa_power.py (from backend/):
    python scripts/punjab_datasets/build_weather_observations.py
"""
from __future__ import annotations

import json
import pathlib
import sys
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from data_processing import cache_dir, datasets_dir  # noqa: E402
from data_processing.data_cleaning import TODAY, clean_number, write_csv  # noqa: E402
from data_processing.district_mapping import CODES, canonical_district  # noqa: E402
from data_processing.fao56 import actual_vp_from_rh_mean, et0_penman_monteith  # noqa: E402
from data_processing.source_tracking import SOURCES  # noqa: E402

COLUMNS = [
    "record_id", "state", "district", "district_code", "observation_date", "latitude", "longitude", "elevation_m",
    "temperature_min_c", "temperature_max_c", "temperature_mean_c", "relative_humidity_percentage", "rainfall_mm",
    "wind_speed_kmh", "solar_radiation_mj_m2", "evapotranspiration_mm", "reference_et_mm", "cloud_cover_percentage",
    "weather_condition", "record_period", "point_basis", "data_provider", "source_url", "data_type", "et0_method", "last_updated",
]
RAINY_DAY_MM = 2.5   # IMD definition of a rainy day


def condition(rain, cloud) -> str | None:
    if rain is not None and rain >= RAINY_DAY_MM:
        return "Rainy day (>= 2.5 mm, IMD definition)"
    if cloud is None:
        return None
    if cloud >= 70:
        return "Mostly cloudy"
    if cloud >= 30:
        return "Partly cloudy"
    return "Mostly clear"


def main() -> None:
    rows = []
    current_year = date.today().year
    src = SOURCES["NASA_POWER"]
    for path in sorted((cache_dir() / "nasa_power").glob("*.json")):
        data = json.loads(path.read_text())
        meta = data["_agrisense"]
        district = canonical_district(meta["district"])
        lon, lat, elev = data["geometry"]["coordinates"]
        p = data["properties"]["parameter"]
        for day_key in sorted(p["T2M"]):
            d = date(int(day_key[:4]), int(day_key[4:6]), int(day_key[6:]))
            tmax, tmin, tmean = (clean_number(p[k][day_key]) for k in ("T2M_MAX", "T2M_MIN", "T2M"))
            rh, rain, ws = clean_number(p["RH2M"][day_key]), clean_number(p["PRECTOTCORR"][day_key]), clean_number(p["WS2M"][day_key])
            rs, cloud, ps = clean_number(p["ALLSKY_SFC_SW_DWN"][day_key]), clean_number(p["CLOUD_AMT"][day_key]), clean_number(p["PS"][day_key])
            et0 = None
            if None not in (tmax, tmin, rh, ws, rs):
                et0 = round(et0_penman_monteith(
                    t_max=tmax, t_min=tmin, ea_kpa=actual_vp_from_rh_mean(rh, tmax, tmin), u2_ms=ws, rs_mj=rs,
                    lat_deg=lat, doy=d.timetuple().tm_yday, elevation_m=elev, pressure_kpa=ps), 2)
            rows.append({
                "record_id": f"WX-{CODES[district]}-{day_key}",
                "state": "Punjab", "district": district, "district_code": CODES[district],
                "observation_date": d.isoformat(), "latitude": meta["point"]["lat"], "longitude": meta["point"]["lon"],
                "elevation_m": round(elev, 1),
                "temperature_min_c": tmin, "temperature_max_c": tmax, "temperature_mean_c": tmean,
                "relative_humidity_percentage": rh, "rainfall_mm": rain,
                "wind_speed_kmh": round(ws * 3.6, 2) if ws is not None else None,
                "solar_radiation_mj_m2": rs, "evapotranspiration_mm": None, "reference_et_mm": et0,
                "cloud_cover_percentage": cloud, "weather_condition": condition(rain, cloud),
                "record_period": "current_year" if d.year == current_year else "historical",
                "point_basis": meta["point"]["point_basis"],
                "data_provider": src["name"], "source_url": src["url"],
                "data_type": "reanalysis",
                "et0_method": "FAO-56 Penman-Monteith (daily, G = 0) computed by AgriSense from the same day's POWER values" if et0 is not None else "not computed: an input was missing",
                "last_updated": TODAY,
            })
    out = datasets_dir() / "weather_observations.csv"
    n = write_csv(out, COLUMNS, rows)
    print(f"{out.name}: {n} rows")


if __name__ == "__main__":
    main()
