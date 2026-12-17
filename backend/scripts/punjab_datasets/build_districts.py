"""Build backend/data/punjab_districts.csv: Punjab's 23 districts with official codes and boundary history.

Inputs: sources/research/punjab_districts_reference.csv (LGD codes from the Local Government Directory dataset on
data.gov.in, Census 2011 codes, Punjab Revenue Department formation notifications; see districts_fao56_notes.md)
and the AgriSense district table (data_processing/district_mapping.py) for the dataset code and the point used
for weather. Blank cells were not stated by any fetched source and stay blank.

Usage (from backend/): python scripts/punjab_datasets/build_districts.py
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from data_processing import datasets_dir  # noqa: E402
from data_processing.data_cleaning import TODAY, clean_text, read_csv, write_csv  # noqa: E402
from data_processing.district_mapping import DISTRICTS, canonical_district, district_points  # noqa: E402

COLUMNS = [
    "district_code", "district", "state", "lgd_district_code", "census_2011_district_code", "headquarters",
    "alternative_names", "year_formed", "formed_from", "polygon_in_boundary_file", "reference_point_lat",
    "reference_point_lon", "reference_point_basis", "source_urls", "notes", "data_type", "last_updated",
]


def main() -> None:
    base = datasets_dir()
    ref = {canonical_district(r["district_name"]): r for r in read_csv(base / "sources" / "research" / "punjab_districts_reference.csv")}
    points = district_points()
    rows = []
    for name, info in DISTRICTS.items():
        r = ref.get(name, {})
        p = points.get(name, {})
        rows.append({
            "district_code": info["code"], "district": name, "state": "Punjab",
            "lgd_district_code": clean_text(r.get("lgd_district_code")),
            "census_2011_district_code": clean_text(r.get("census_2011_district_code")),
            "headquarters": clean_text(r.get("headquarters")), "alternative_names": clean_text(r.get("alternative_names")),
            "year_formed": clean_text(r.get("year_formed")), "formed_from": clean_text(r.get("formed_from")),
            "polygon_in_boundary_file": "no (inside Sangrur in geoBoundaries 2021)" if name == "Malerkotla" else "yes",
            "reference_point_lat": p.get("lat"), "reference_point_lon": p.get("lon"), "reference_point_basis": p.get("point_basis"),
            "source_urls": clean_text(r.get("source_urls")), "notes": clean_text(r.get("notes")),
            "data_type": "official_reference", "last_updated": TODAY,
        })
    target = base / "punjab_districts.csv"
    print(f"{target.name}: {write_csv(target, COLUMNS, rows)} rows; without LGD code: "
          f"{[r['district'] for r in rows if not r['lgd_district_code']] or 'none'}")


if __name__ == "__main__":
    main()
