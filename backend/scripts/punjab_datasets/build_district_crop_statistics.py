"""Build backend/data/punjab_district_crop_statistics.csv (official district APY statistics, 1997-98 to 2024-25).

Inputs (raw snapshots, never edited):
  * backend/data/sources/punjab_apy/des_1997_2013/crop_*.html  DES APY, 1997-98 .. 2013-14 (fetched 17 Dec 2026)
  * backend/data/punjab_crop_area_2014_2025.csv                DES APY 2014-15 .. 2022-23 + UPAg 2023-24, 2024-25
    (built by scripts/punjab_crop_stats/build_punjab_crop_dataset.py from the saved snapshots)

Rules
  * Every number is as published (unit conversions only: cotton bales of 170 kg -> tonnes of lint; t/ha -> kg/ha).
    Rice production is in milled-rice terms (DES convention).
  * Each record keeps the boundary it was published on (`geographic_boundary_version`): before a new district
    was carved out, the parent's figure includes that area. Nothing is re-allocated between districts.
  * crop_area_percentage = crop area / total APY-reported cropped area of the same district and agricultural
    year (all seasons; the denominator is in total_cultivated_area_hectares). APY does not cover fruits,
    vegetables or fodder, so this is not the official gross cropped area.
  * Harvested area, irrigated area and rainfed area are not published in APY: left empty.
  * State totals are never mixed in: district rows only.

Run from backend/:  python scripts/punjab_datasets/build_district_crop_statistics.py
"""
from __future__ import annotations

import html as htmllib
import pathlib
import sys
from collections import defaultdict

BACKEND = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts" / "punjab_crop_stats"))
import build_punjab_crop_dataset as apy  # noqa: E402

from data_processing import datasets_dir  # noqa: E402
from data_processing.data_cleaning import TODAY, clean_number, read_csv, write_csv  # noqa: E402
from data_processing.district_mapping import CODES, boundary_version, canonical_district  # noqa: E402
from data_processing.source_tracking import SOURCES  # noqa: E402

HIST_DIR = BACKEND / "data" / "sources" / "punjab_apy" / "des_1997_2013"
RECENT_CSV = BACKEND / "data" / "punjab_crop_area_2014_2025.csv"
HIST_LAST_YEAR = 2013   # 2013-14; later years come from RECENT_CSV

COLUMNS = [
    "record_id", "state", "district", "district_code", "agricultural_year", "financial_year", "crop_name",
    "crop_scientific_name", "season", "cultivated_area_hectares", "harvested_area_hectares", "production_tonnes",
    "yield_kg_per_hectare", "total_cultivated_area_hectares", "crop_area_percentage", "irrigation_area_hectares",
    "irrigated_area_percentage", "rainfed_area_hectares", "source_name", "source_url", "publication_year", "data_type",
    "geographic_boundary_version", "last_updated",
    "district_as_published", "crop_as_published", "season_as_published", "production_unit_note", "denominator_definition",
]

SCIENTIFIC = {
    "Rice": "Oryza sativa", "Wheat": "Triticum aestivum", "Maize": "Zea mays", "Barley": "Hordeum vulgare",
    "Bajra": "Pennisetum glaucum", "Jowar": "Sorghum bicolor", "Tur (Arhar)": "Cajanus cajan", "Moong": "Vigna radiata",
    "Urad": "Vigna mungo", "Gram": "Cicer arietinum", "Lentil (Masoor)": "Lens culinaris",
    "Rapeseed & Mustard": "Brassica spp.", "Groundnut": "Arachis hypogaea", "Sesamum": "Sesamum indicum",
    "Sunflower": "Helianthus annuus", "Cotton (lint)": "Gossypium spp.", "Sugarcane": "Saccharum officinarum (hybrids)",
    "Guar Seed": "Cyamopsis tetragonoloba", "Soybean": "Glycine max", "Linseed": "Linum usitatissimum",
    "Moth": "Vigna aconitifolia", "Peas & Beans (Pulses)": "Pisum sativum / Phaseolus spp.",
}
UNIT_NOTE = {"Rice": "Production in milled rice (DES convention), not paddy",
             "Cotton (lint)": "Production in tonnes of lint, converted from bales of 170 kg"}


def _crop(name: str) -> str:
    try:
        return apy.canonical_crop(name)
    except KeyError:
        return " ".join(htmllib.unescape(name).split())


def load_historical() -> list[dict]:
    out = []
    for path in sorted(HIST_DIR.glob("crop_*.html")):
        for r in apy.parse_des_report(path):
            if r["district_pub"].lower().startswith("punjab") or r["start_year"] > HIST_LAST_YEAR:
                continue
            if r["season_pub"].strip().lower() == "total":
                continue
            if r["area"] is None and r["production"] is None:
                continue
            crop = _crop(r["crop_pub"])
            production, yld = r["production"], r["yield"]
            if "Bales" in r["production_unit"] and production is not None:
                production = production * apy.COTTON_BALE_KG / 1000.0
            if yld is not None:
                if "Bales" in r["yield_unit"]:
                    yld = yld * apy.COTTON_BALE_KG
                elif "Tonne/Hectare" in r["yield_unit"]:
                    yld = yld * 1000.0
            out.append({
                "start_year": r["start_year"], "season": apy.normalize_season(crop, r["season_pub"]),
                "district": canonical_district(r["district_pub"]), "crop": crop,
                "area": r["area"], "production": production, "yield": yld, "source": "DES_APY",
                "district_pub": r["district_pub"], "crop_pub": htmllib.unescape(r["crop_pub"]), "season_pub": r["season_pub"],
            })
    return out


def load_recent() -> list[dict]:
    out = []
    for r in read_csv(RECENT_CSV):
        out.append({
            "start_year": int(r["year"][:4]), "season": r["season"], "district": canonical_district(r["district"]),
            "crop": r["crop"], "area": clean_number(r["area_hectares"]), "production": clean_number(r["production_tonnes"]),
            "yield": clean_number(r["yield_kg_per_ha"]), "source": "UPAG_APY" if "UPAg" in r["source"] else "DES_APY",
            "district_pub": r["district_as_published"], "crop_pub": r["crop_as_published"], "season_pub": r["season_as_published"],
        })
    return out


def main() -> None:
    rows = load_historical() + load_recent()
    # one record per district x year x season x crop; a duplicate would be a parsing error
    seen = set()
    for r in rows:
        key = (r["district"], r["start_year"], r["season"], r["crop"])
        if key in seen:
            raise ValueError(f"duplicate statistic {key}")
        seen.add(key)
    first_year = {}
    for r in rows:
        first_year[r["district"]] = min(first_year.get(r["district"], 9999), r["start_year"])
    totals = defaultdict(float)
    for r in rows:
        if r["area"] is not None:
            totals[(r["district"], r["start_year"])] += r["area"]

    out = []
    for i, r in enumerate(sorted(rows, key=lambda x: (x["start_year"], x["district"], x["season"], x["crop"])), 1):
        total = totals[(r["district"], r["start_year"])]
        src = SOURCES[r["source"]]
        year = apy.year_label(r["start_year"])
        out.append({
            "record_id": f"STAT-{i:06d}", "state": "Punjab", "district": r["district"], "district_code": CODES[r["district"]],
            "agricultural_year": year, "financial_year": None,
            "crop_name": r["crop"], "crop_scientific_name": SCIENTIFIC.get(r["crop"]), "season": r["season"],
            "cultivated_area_hectares": r["area"], "harvested_area_hectares": None,
            "production_tonnes": round(r["production"], 1) if r["production"] is not None else None,
            "yield_kg_per_hectare": round(r["yield"], 1) if r["yield"] is not None else None,
            "total_cultivated_area_hectares": round(total, 1) if total else None,
            "crop_area_percentage": round(r["area"] / total * 100, 3) if r["area"] is not None and total else None,
            "irrigation_area_hectares": None, "irrigated_area_percentage": None, "rainfed_area_hectares": None,
            "source_name": src["name"], "source_url": src["url"],
            "publication_year": f"Final estimate for {year}",
            "data_type": "official_statistics",
            "geographic_boundary_version": boundary_version(r["district"], first_year, r["start_year"]),
            "last_updated": TODAY,
            "district_as_published": r["district_pub"], "crop_as_published": r["crop_pub"], "season_as_published": r["season_pub"],
            "production_unit_note": UNIT_NOTE.get(r["crop"]),
            "denominator_definition": "Sum of APY-reported area of all crops, all seasons, same district and agricultural year (excludes fruits, vegetables, fodder)",
        })
    target = datasets_dir() / "punjab_district_crop_statistics.csv"
    n = write_csv(target, COLUMNS, out)
    years = sorted({r["start_year"] for r in rows})
    print(f"{target.name}: {n} rows, {apy.year_label(years[0])} to {apy.year_label(years[-1])}, "
          f"{len({r['crop'] for r in rows})} crops; first own year per new district: "
          + ", ".join(f"{d} {apy.year_label(y)}" for d, y in sorted(first_year.items(), key=lambda x: x[1]) if y > years[0]))


if __name__ == "__main__":
    main()
