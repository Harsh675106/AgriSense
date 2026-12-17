"""Sample SoilGrids 2.0 soil properties on a regular ~2 km grid over Punjab (Earth Engine).

Grid: every GRID_DEG degrees (0.02 deg, about 1.9 km E-W x 2.2 km N-S) inside the 22 district polygons
(geoBoundaries 2021). Each point takes the value of the 250 m SoilGrids cell it falls in, so the values
are digital-soil-map predictions (ISRIC SoilGrids 2.0, Poggio et al. 2021), not soil tests.

Layers (Earth Engine community catalog, projects/soilgrids-isric/*_mean), depths 0-5, 5-15, 15-30,
30-60, 60-100 cm: sand, silt, clay (g/kg), phh2o (pH x 10), soc (dg/kg), bdod (cg/cm3),
nitrogen (cg/kg), cec (mmol(c)/kg). Also the ESA WorldCover 2021 land-cover class at the point.
Raw values are cached in backend/data/.cache/soilgrids/ (git-ignored); build_soil_properties.py
turns them into soil_properties.csv.

Usage (from backend/):
    python scripts/punjab_datasets/sample_soilgrids.py
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import ee  # noqa: E402
from shapely.geometry import Point  # noqa: E402

from app.services.gee.gee_service import gee_get_info, initialize_gee  # noqa: E402
from data_processing import cache_dir  # noqa: E402
from data_processing.district_mapping import _polygons  # noqa: E402

GRID_DEG = 0.02
PROPERTIES = ["sand", "silt", "clay", "phh2o", "soc", "bdod", "nitrogen", "cec"]
DEPTHS = ["0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm"]
BATCH = 1500
OUT = cache_dir() / "soilgrids"


def grid_points() -> list[dict]:
    polys = _polygons()
    minx = min(p.bounds[0] for _, p in polys); miny = min(p.bounds[1] for _, p in polys)
    maxx = max(p.bounds[2] for _, p in polys); maxy = max(p.bounds[3] for _, p in polys)
    pts = []
    i = 0
    lat = round(miny + GRID_DEG / 2, 4)
    while lat < maxy:
        lon = round(minx + GRID_DEG / 2, 4)
        while lon < maxx:
            p = Point(lon, lat)
            for name, poly in polys:
                if poly.contains(p):
                    i += 1
                    pts.append({"pid": f"SG-{i:05d}", "district": name, "lon": lon, "lat": lat})
                    break
            lon = round(lon + GRID_DEG, 4)
        lat = round(lat + GRID_DEG, 4)
    return pts


def main() -> None:
    initialize_gee()
    OUT.mkdir(parents=True, exist_ok=True)
    pts = grid_points()
    print(f"{len(pts)} grid points inside Punjab", flush=True)
    stack = None
    for prop in PROPERTIES:
        img = ee.Image(f"projects/soilgrids-isric/{prop}_mean").select([f"{prop}_{d}_mean" for d in DEPTHS])
        stack = img if stack is None else stack.addBands(img)
    stack = stack.addBands(ee.ImageCollection("ESA/WorldCover/v200").first().select("Map").rename("worldcover_2021"))
    for b in range(0, len(pts), BATCH):
        target = OUT / f"batch_{b // BATCH:03d}.json"
        if target.exists():
            continue
        chunk = pts[b:b + BATCH]
        fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([p["lon"], p["lat"]]), {"pid": p["pid"]}) for p in chunk])
        for attempt in range(3):
            try:
                res = gee_get_info(stack.reduceRegions(collection=fc, reducer=ee.Reducer.first(), scale=250, tileScale=4))
                values = {f["properties"]["pid"]: f["properties"] for f in res["features"]}
                rows = [{**p, **{k: v for k, v in values.get(p["pid"], {}).items() if k != "pid"}} for p in chunk]
                target.write_text(json.dumps({"retrieved": time.strftime("%Y-%m-%d"), "grid_deg": GRID_DEG, "rows": rows}))
                print(f"batch {b // BATCH}: {len(rows)} points", flush=True)
                break
            except Exception as exc:  # noqa: BLE001
                print(f"batch {b // BATCH}: attempt {attempt + 1} failed: {str(exc)[:200]}", flush=True)
                time.sleep(20)


if __name__ == "__main__":
    main()
