"""Download daily NASA POWER weather for one point per Punjab district (raw JSON, cached).

API: https://power.larc.nasa.gov/api/temporal/daily/point (community AG, units MJ/m2/day for radiation).
Parameters: T2M, T2M_MAX, T2M_MIN, RH2M, PRECTOTCORR, WS2M, ALLSKY_SFC_SW_DWN, CLOUD_AMT, PS.
NASA POWER meteorology comes from the MERRA-2 reanalysis and solar radiation from CERES / FLASHFlux:
modelled / satellite-derived values on a ~0.5 x 0.625 degree grid, not station measurements.

Usage (from backend/):
    python scripts/punjab_datasets/fetch_nasa_power.py 2022-01-01 2026-12-14
"""
from __future__ import annotations

import json
import sys
import time

import requests

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from data_processing import cache_dir  # noqa: E402
from data_processing.district_mapping import district_points  # noqa: E402

API = "https://power.larc.nasa.gov/api/temporal/daily/point"
PARAMETERS = "T2M,T2M_MAX,T2M_MIN,RH2M,PRECTOTCORR,WS2M,ALLSKY_SFC_SW_DWN,CLOUD_AMT,PS"


def main() -> None:
    start, end = sys.argv[1], sys.argv[2]
    out = cache_dir() / "nasa_power"
    out.mkdir(parents=True, exist_ok=True)
    for district, pt in district_points().items():
        target = out / f"{district.replace(' ', '_')}_{start}_{end}.json"
        if target.exists():
            continue
        params = {
            "parameters": PARAMETERS, "community": "AG", "longitude": pt["lon"], "latitude": pt["lat"],
            "start": start.replace("-", ""), "end": end.replace("-", ""), "format": "JSON",
        }
        for attempt in range(4):
            try:
                r = requests.get(API, params=params, timeout=180, headers={"User-Agent": "AgriSense-dataset-builder"})
                r.raise_for_status()
                data = r.json()
                data["_agrisense"] = {"district": district, "point": pt, "request_url": r.url,
                                      "retrieved": time.strftime("%Y-%m-%d")}
                target.write_text(json.dumps(data))
                print(f"{district}: {len(data['properties']['parameter']['T2M'])} days", flush=True)
                break
            except Exception as exc:  # noqa: BLE001
                print(f"{district}: attempt {attempt + 1} failed: {exc}", flush=True)
                time.sleep(10 * (attempt + 1))
        time.sleep(1.0)


if __name__ == "__main__":
    main()
