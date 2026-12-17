"""Sentinel-2 observations of random cropland plots across Punjab, with the AgriSense masking and indices.

Plots: PLOTS_PER_DISTRICT random 70 m x 70 m squares per district polygon (geoBoundaries 2021, 22 polygons),
centred on ESA WorldCover 2021 cropland pixels whose surrounding 40 m is also cropland, at least 500 m apart.
They are sampling units, not farm fields: nobody's field boundary or name is involved. Seeded, so the same
plots come back on every run.

For every Sentinel-2 L2A scene (COPERNICUS/S2_SR_HARMONIZED + Cloud Score+) from START to END over a plot:
  * over the plot shrunk by 10 m (the app's analysis geometry): mean NDVI, EVI, NDMI, NDWI, NDRE, GNDVI, SAVI,
    BSI of the clear pixels, and clear / total / Cloud Score+ pixel counts (app's sentinel2_service masks);
  * over the whole plot: the share of clear pixels in each canopy class (app's canopy_classes thresholds).
Raw rows are cached per district and month in backend/data/.cache/s2_plots/ (git-ignored).

Usage (from backend/):
    python scripts/punjab_datasets/sample_s2_plots.py 2023-01-01 2026-12-17
"""
from __future__ import annotations

import gzip
import json
import math
import os
import pathlib
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import ee  # noqa: E402

from app.services.gee import canopy_classes as cc  # noqa: E402
from app.services.gee.gee_service import gee_get_info, initialize_gee  # noqa: E402
from app.services.gee.s2_cleaning import INDEX_KEYS  # noqa: E402
from app.services.gee.sentinel2_service import calculate_indices, mask_s2_clouds, s2_collection  # noqa: E402
from data_processing import cache_dir  # noqa: E402
from data_processing.district_mapping import CODES, _polygons  # noqa: E402

PLOTS_PER_DISTRICT = 15      # selected (plots.json)
PLOTS_USED = 15              # sampled per district (all selected plots)
PLOT_SIZE_M = 70.0
INNER_BUFFER_M = 10.0
MIN_SPACING_M = 500.0
SEED = 20261217
CLASS_BANDS = ["dense_canopy", "sparse_canopy", "bare_soil", "water", "other"]

OUT = cache_dir() / "s2_plots"


def _square(lon: float, lat: float, half_m: float) -> list:
    dlon = half_m / (111_320.0 * math.cos(math.radians(lat)))
    dlat = half_m / 110_574.0
    return [[lon - dlon, lat - dlat], [lon + dlon, lat - dlat], [lon + dlon, lat + dlat], [lon - dlon, lat + dlat], [lon - dlon, lat - dlat]]


def _dist_m(a, b) -> float:
    dx = (a[0] - b[0]) * 111_320.0 * math.cos(math.radians(a[1]))
    dy = (a[1] - b[1]) * 110_574.0
    return math.hypot(dx, dy)


def select_plots() -> list[dict]:
    target = OUT / "plots.json"
    if target.exists():
        return json.loads(target.read_text())
    from shapely.geometry import mapping
    worldcover = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    core = worldcover.eq(40).focalMin(radius=40, kernelType="square", units="meters").selfMask().rename("c").toInt()
    plots = []
    for district, poly in _polygons():
        region = ee.Geometry(mapping(poly.simplify(0.002)))
        pts = gee_get_info(core.stratifiedSample(numPoints=PLOTS_PER_DISTRICT * 6, classBand="c", region=region,
                                                 scale=10, seed=SEED, geometries=True))
        chosen = []
        for f in pts.get("features", []):
            lon, lat = f["geometry"]["coordinates"]
            if all(_dist_m((lon, lat), c) >= MIN_SPACING_M for c in chosen):
                chosen.append((lon, lat))
            if len(chosen) == PLOTS_PER_DISTRICT:
                break
        for i, (lon, lat) in enumerate(chosen, 1):
            plots.append({"plot_id": f"PBS-{CODES[district][3:]}-{i:02d}", "district": district,
                          "lon": round(lon, 6), "lat": round(lat, 6)})
        print(f"{district}: {len(chosen)} plots", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"seed": SEED, "plot_size_m": PLOT_SIZE_M, "inner_buffer_m": INNER_BUFFER_M,
                                  "selection": "ESA WorldCover v200 (2021) cropland, 40 m cropland neighbourhood, >= 500 m apart",
                                  "plots": plots}, indent=1))
    return json.loads(target.read_text())


def _months(start: str, end: str) -> list[tuple[str, str]]:
    """Calendar-month chunks: one district-month is about 20 s of Earth Engine work (measured 17 Dec 2026)."""
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    out = []
    y, m = s.year, s.month
    while True:
        ms = date(y, m, 1)
        me = date(y + (m == 12), m % 12 + 1, 1)
        if ms >= e:
            break
        out.append((max(ms, s).isoformat(), min(me, e).isoformat()))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def reduce_chunk(plots: list[dict], start: str, end: str) -> list[dict]:
    """One Earth Engine request: for every scene, one reduceRegions over the plots. Index bands are masked to the
    inner square (plot shrunk by 10 m, the app's analysis geometry); class shares and counts use the whole plot."""
    full_fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Polygon([_square(p["lon"], p["lat"], PLOT_SIZE_M / 2)]), {"pid": p["plot_id"]}) for p in plots])
    inner_fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Polygon([_square(p["lon"], p["lat"], PLOT_SIZE_M / 2 - INNER_BUFFER_M)])) for p in plots])
    inner_mask = ee.Image(0).byte().paint(inner_fc, 1)
    reducer = ee.Reducer.mean().combine(ee.Reducer.count(), sharedInputs=True)

    def per_image(img):
        masked = calculate_indices(mask_s2_clouds(img))
        ndvi, ndwi = masked.select("NDVI"), masked.select("NDWI")
        not_dark = img.select("SCL").neq(cc.SCL_DARK_AREA)
        inner = (masked.select(list(INDEX_KEYS)).addBands(ee.Image.constant(1).rename("total"))
                 .addBands(img.select("cs_cdf").rename("cs_avail")).updateMask(inner_mask))
        classes = ee.Image.cat([
            ndvi.gte(cc.DENSE_NDVI).And(not_dark),
            ndvi.gte(cc.SPARSE_NDVI).And(ndvi.lt(cc.DENSE_NDVI)).And(not_dark),
            ndvi.lt(cc.SPARSE_NDVI).And(ndwi.gt(cc.WATER_NDWI).Not()).And(not_dark),
            ndvi.lt(cc.SPARSE_NDVI).And(ndwi.gt(cc.WATER_NDWI)).And(not_dark),
            not_dark.Not(),
        ]).rename(CLASS_BANDS).toFloat().updateMask(ndvi.mask())
        stack = inner.addBands(classes).addBands(ndvi.rename("ndvi_full")).addBands(ee.Image.constant(1).rename("plot_total"))
        props = {"scene_id": img.id(), "date": img.date().format("YYYY-MM-dd"), "tile_cloud_pct": img.get("CLOUDY_PIXEL_PERCENTAGE")}
        return stack.reduceRegions(collection=full_fc, reducer=reducer, scale=10, tileScale=2).map(
            lambda f: ee.Feature(None, f.toDictionary()).set(props))

    rows = s2_collection(full_fc.geometry()).filterDate(start, end).map(per_image).flatten().filter(ee.Filter.gt("total_count", 0))
    return [f["properties"] for f in gee_get_info(rows).get("features", [])]


def main() -> None:
    start, end = sys.argv[1], sys.argv[2]
    initialize_gee()
    info = select_plots()
    by_district: dict[str, list[dict]] = {}
    for p in info["plots"]:
        if len(by_district.get(p["district"], [])) < PLOTS_USED:
            by_district.setdefault(p["district"], []).append(p)
    jobs = []
    for district, plots in by_district.items():
        for qs, qe in _months(start, end):
            target = OUT / f"v2_{district.replace(' ', '_')}_{qs}_{qe}.json.gz"
            if not target.exists():
                jobs.append((district, plots, qs, qe, target))
    print(f"{len(jobs)} district-month chunks to fetch", flush=True)

    def run(job):
        district, plots, qs, qe, target = job
        for attempt in range(3):
            try:
                t0 = time.time()
                rows = reduce_chunk(plots, qs, qe)
                with gzip.open(target, "wt", encoding="utf-8") as fh:
                    json.dump({"district": district, "start": qs, "end": qe, "retrieved": date.today().isoformat(), "rows": rows}, fh)
                return f"{district} {qs}: {len(rows)} rows in {time.time() - t0:.0f}s"
            except Exception as exc:  # noqa: BLE001
                err = str(exc)[:200]
                print(f"{district} {qs}: attempt {attempt + 1} failed: {err}", flush=True)
                time.sleep(15 * (attempt + 1))
        return f"{district} {qs}: FAILED {err}"

    with ThreadPoolExecutor(max_workers=int(os.getenv('S2_WORKERS', '2'))) as pool:
        for fut in as_completed([pool.submit(run, j) for j in jobs]):
            print(fut.result(), flush=True)


if __name__ == "__main__":
    main()
