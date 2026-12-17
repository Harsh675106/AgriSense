"""Build backend/data/soil_properties.csv from the cached SoilGrids 2.0 grid samples.

One row per grid point (~2 km grid). Topsoil properties are the thickness-weighted mean of the 0-5, 5-15
and 15-30 cm layers. Field capacity / wilting point use the same Saxton & Rawls (2006) equations as the
app's irrigation engine (app/services/gee/soil_service.py); available water capacity integrates all five
layers to 100 cm. Ksat (Saxton & Rawls 2006 eq. 16) is given as the infiltration indicator.
Not in these sources, so left empty: electrical conductivity, available N/P/K, drainage class, soil depth.

Run after sample_soilgrids.py (from backend/):
    python scripts/punjab_datasets/build_soil_properties.py
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from app.services.gee.soil_service import saxton_rawls  # noqa: E402
from data_processing import cache_dir, datasets_dir  # noqa: E402
from data_processing.data_cleaning import TODAY, write_csv  # noqa: E402
from data_processing.district_mapping import CODES  # noqa: E402
from data_processing.source_tracking import SOURCES  # noqa: E402

COLUMNS = [
    "record_id", "state", "district", "district_code", "soil_mapping_unit", "soil_type", "soil_texture",
    "sand_percentage", "silt_percentage", "clay_percentage", "soil_ph", "electrical_conductivity",
    "organic_carbon_percentage", "available_nitrogen", "available_phosphorus", "available_potassium",
    "bulk_density", "field_capacity", "permanent_wilting_point", "available_water_capacity", "infiltration_rate",
    "drainage_class", "soil_depth_cm", "latitude", "longitude", "geographical_source", "source_name", "source_url",
    "reference_year", "data_type", "confidence_level", "last_updated",
    "depth_interval_cm", "total_nitrogen_g_per_kg", "cec_cmol_per_kg", "land_cover_worldcover_2021", "derivation",
]
DEPTHS = [("0-5cm", 5), ("5-15cm", 10), ("15-30cm", 15), ("30-60cm", 30), ("60-100cm", 40)]
WORLDCOVER = {10: "Tree cover", 20: "Shrubland", 30: "Grassland", 40: "Cropland", 50: "Built-up", 60: "Bare / sparse vegetation",
              70: "Snow and ice", 80: "Permanent water bodies", 90: "Herbaceous wetland", 95: "Mangroves", 100: "Moss and lichen"}


def usda_texture(sand: float, silt: float, clay: float) -> str:
    """USDA texture class (soil texture triangle)."""
    if silt + 1.5 * clay < 15:
        return "Sand"
    if silt + 1.5 * clay >= 15 and silt + 2 * clay < 30:
        return "Loamy sand"
    if (7 <= clay < 20 and sand > 52 and silt + 2 * clay >= 30) or (clay < 7 and silt < 50 and silt + 2 * clay >= 30):
        return "Sandy loam"
    if 7 <= clay < 27 and 28 <= silt < 50 and sand <= 52:
        return "Loam"
    if (silt >= 50 and 12 <= clay < 27) or (50 <= silt < 80 and clay < 12):
        return "Silt loam"
    if silt >= 80 and clay < 12:
        return "Silt"
    if 20 <= clay < 35 and silt < 28 and sand > 45:
        return "Sandy clay loam"
    if 27 <= clay < 40 and 20 < sand <= 45:
        return "Clay loam"
    if 27 <= clay < 40 and sand <= 20:
        return "Silty clay loam"
    if clay >= 35 and sand > 45:
        return "Sandy clay"
    if clay >= 40 and silt >= 40:
        return "Silty clay"
    return "Clay"


TEXTURE_GROUP = {
    "Sand": "Light (coarse-textured)", "Loamy sand": "Light (coarse-textured)", "Sandy loam": "Light (coarse-textured)",
    "Loam": "Medium", "Silt loam": "Medium", "Silt": "Medium", "Sandy clay loam": "Medium",
    "Clay loam": "Heavy (fine-textured)", "Silty clay loam": "Heavy (fine-textured)", "Sandy clay": "Heavy (fine-textured)",
    "Silty clay": "Heavy (fine-textured)", "Clay": "Heavy (fine-textured)",
}


def ksat_mm_h(sand_pct: float, clay_pct: float, om_pct: float) -> float:
    """Saturated hydraulic conductivity, Saxton & Rawls (2006) eqs. 1-3, 5, 15-16 (density factor 1)."""
    s, c, om = sand_pct / 100, clay_pct / 100, max(0.0, min(om_pct, 8.0))
    fc, wp = saxton_rawls(sand_pct, clay_pct, om_pct)
    ts33t = 0.278 * s + 0.034 * c + 0.022 * om - 0.018 * s * om - 0.027 * c * om - 0.584 * s * c + 0.078
    ts33 = ts33t + (0.636 * ts33t - 0.107)
    theta_s = fc + ts33 - 0.097 * s + 0.043
    b = (math.log(1500) - math.log(33)) / (math.log(fc) - math.log(wp))
    lam = 1 / b
    return 1930 * max(theta_s - fc, 0.0) ** (3 - lam)


def main() -> None:
    rows = []
    src = SOURCES["SOILGRIDS2"]
    skipped = 0
    for path in sorted((cache_dir() / "soilgrids").glob("batch_*.json")):
        for r in json.loads(path.read_text())["rows"]:
            layer = {}
            ok = True
            for d, _ in DEPTHS:
                vals = {p: r.get(f"{p}_{d}_mean") for p in ("sand", "silt", "clay", "phh2o", "soc", "bdod", "nitrogen", "cec")}
                if any(vals[p] in (None, 0) for p in ("sand", "silt", "clay")):
                    ok = False
                    break
                layer[d] = vals
            if not ok:
                skipped += 1   # SoilGrids masks water bodies and built-up land: no prediction there
                continue
            top = DEPTHS[:3]
            wsum = sum(t for _, t in top)

            def top_mean(prop, scale):
                vals = [(layer[d][prop], t) for d, t in top if layer[d][prop] is not None]
                if not vals:
                    return None
                return sum(v * t for v, t in vals) / sum(t for _, t in vals) / scale

            sand, silt, clay = top_mean("sand", 10), top_mean("silt", 10), top_mean("clay", 10)
            total = sand + silt + clay
            sand, silt, clay = sand * 100 / total, silt * 100 / total, clay * 100 / total   # SoilGrids fractions need not sum to 1000 exactly
            oc = top_mean("soc", 100)            # dg/kg -> %
            om = oc * 1.724 if oc is not None else 0.0
            fc, wp = saxton_rawls(sand, clay, om)
            awc = 0.0
            for d, t in DEPTHS:
                ls, lc, lsilt = layer[d]["sand"] / 10, layer[d]["clay"] / 10, layer[d]["silt"] / 10
                tot = ls + lc + lsilt
                loc = (layer[d]["soc"] or 0) / 100 * 1.724
                lfc, lwp = saxton_rawls(ls * 100 / tot, lc * 100 / tot, loc)
                awc += max(lfc - lwp, 0.0) * t * 10     # mm in this layer
            texture = usda_texture(sand, silt, clay)
            lc_code = r.get("worldcover_2021")
            land = WORLDCOVER.get(int(lc_code)) if lc_code is not None else None
            rows.append({
                "record_id": f"SOIL-{r['pid']}", "state": "Punjab", "district": r["district"], "district_code": CODES[r["district"]],
                "soil_mapping_unit": f"SoilGrids 2.0 250 m cell at grid point {r['pid']}",
                "soil_type": TEXTURE_GROUP[texture], "soil_texture": texture,
                "sand_percentage": round(sand, 1), "silt_percentage": round(silt, 1), "clay_percentage": round(clay, 1),
                "soil_ph": round(top_mean("phh2o", 10), 2) if top_mean("phh2o", 10) else None,
                "electrical_conductivity": None,
                "organic_carbon_percentage": round(oc, 3) if oc is not None else None,
                "available_nitrogen": None, "available_phosphorus": None, "available_potassium": None,
                "bulk_density": round(top_mean("bdod", 100), 3) if top_mean("bdod", 100) else None,
                "field_capacity": fc, "permanent_wilting_point": wp,
                "available_water_capacity": round(awc, 1),
                "infiltration_rate": round(ksat_mm_h(sand, clay, om), 1),
                "drainage_class": None, "soil_depth_cm": None,
                "latitude": r["lat"], "longitude": r["lon"],
                "geographical_source": "Regular 0.02 degree grid point inside the geoBoundaries 2021 district polygon",
                "source_name": src["name"], "source_url": src["url"], "reference_year": 2021,
                "data_type": "digital_soil_map",
                "confidence_level": "Low" if land in ("Built-up", "Permanent water bodies", "Herbaceous wetland") else "Medium",
                "last_updated": TODAY,
                "depth_interval_cm": "0-30 (texture, pH, OC, BD, FC, PWP, Ksat); 0-100 (AWC)",
                "total_nitrogen_g_per_kg": round(top_mean("nitrogen", 100), 3) if top_mean("nitrogen", 100) else None,
                "cec_cmol_per_kg": round(top_mean("cec", 10), 1) if top_mean("cec", 10) else None,
                "land_cover_worldcover_2021": land,
                "derivation": "FC/PWP/AWC/Ksat: Saxton & Rawls (2006) from SoilGrids sand, clay and organic matter (OC x 1.724)",
            })
    out = datasets_dir() / "soil_properties.csv"
    n = write_csv(out, COLUMNS, rows)
    print(f"{out.name}: {n} rows ({skipped} grid points without a SoilGrids prediction: water or built-up)")


if __name__ == "__main__":
    main()
