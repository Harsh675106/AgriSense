"""Extract Punjab district polygons from geoBoundaries IND ADM2 into data/punjab_districts.geojson.

Source: geoBoundaries gbOpen IND ADM2 (boundary year 2021; source: Pathways Data Pvt. Ltd. /
lgdirectory.gov.in; licence ODbL 1.0), simplified geometry, release commit 9469f09:
https://github.com/wmgeolab/geoBoundaries/raw/9469f09/releaseData/gbOpen/IND/ADM2/geoBoundaries-IND-ADM2_simplified.geojson

The file has 22 Punjab districts: Malerkotla (2021) is still inside Sangrur, which is why the
crop priors merge Malerkotla into Sangrur.

Usage (from backend/):
    python scripts/punjab_crop_stats/build_punjab_districts_geojson.py [path-or-url-to-IND-ADM2-geojson]
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

from shapely.geometry import box, mapping, shape

BACKEND = pathlib.Path(__file__).resolve().parents[2]
OUT = BACKEND / "data" / "punjab_districts.geojson"
SOURCE_URL = ("https://github.com/wmgeolab/geoBoundaries/raw/9469f09/releaseData/gbOpen/IND/ADM2/"
              "geoBoundaries-IND-ADM2_simplified.geojson")

# geoBoundaries shapeName -> canonical name used in punjab_crop_area_2014_2025.csv
PUNJAB = {
    "Amritsar": "Amritsar", "Barnala": "Barnala", "Bathinda": "Bathinda", "Faridkot": "Faridkot",
    "Fatehgarh Sahib": "Fatehgarh Sahib", "Fazilka": "Fazilka", "Firozpur": "Ferozepur",
    "Gurdaspur": "Gurdaspur", "Hoshiarpur": "Hoshiarpur", "Jalandhar": "Jalandhar",
    "Kapurthala": "Kapurthala", "Ludhiana": "Ludhiana", "Mansa": "Mansa", "Moga": "Moga",
    "Muktsar": "Sri Muktsar Sahib", "Pathankot": "Pathankot", "Patiala": "Patiala",
    "Rupnagar": "Rupnagar", "Sahibzada Ajit Singh Nagar": "Sahibzada Ajit Singh Nagar",
    "Sangrur": "Sangrur", "Shahid Bhagat Singh Nagar": "Shahid Bhagat Singh Nagar",
    "Tarn Taran": "Tarn Taran",
}
PUNJAB_BBOX = box(73.8, 29.5, 77.0, 32.6)


def _round(coords, nd=5):
    if isinstance(coords, (list, tuple)) and coords and isinstance(coords[0], (int, float)):
        return [round(c, nd) for c in coords]
    return [_round(c, nd) for c in coords]


def main() -> None:
    src = sys.argv[1] if len(sys.argv) > 1 else SOURCE_URL
    if src.startswith("http"):
        raw = subprocess.run(["curl", "-sSL", "-m", "300", src], capture_output=True, text=True, check=True).stdout
        data = json.loads(raw)
    else:
        data = json.loads(pathlib.Path(src).read_text())
    features = []
    for feat in data["features"]:
        name = feat["properties"].get("shapeName")
        geom = shape(feat["geometry"])
        if name in PUNJAB and geom.representative_point().within(PUNJAB_BBOX):
            gj = mapping(geom.buffer(0) if not geom.is_valid else geom)
            features.append({
                "type": "Feature",
                "properties": {"district": PUNJAB[name], "shapeName": name, "shapeID": feat["properties"].get("shapeID")},
                "geometry": {"type": gj["type"], "coordinates": _round(gj["coordinates"])},
            })
    missing = sorted(set(PUNJAB) - {f["properties"]["shapeName"] for f in features})
    if missing:
        raise SystemExit(f"Missing Punjab districts in source: {missing}")
    OUT.write_text(json.dumps({
        "type": "FeatureCollection",
        "name": "punjab_districts",
        "source": SOURCE_URL,
        "license": "ODbL 1.0 (geoBoundaries gbOpen; source Pathways Data Pvt. Ltd., lgdirectory.gov.in; boundary year 2021)",
        "features": sorted(features, key=lambda f: f["properties"]["district"]),
    }, separators=(",", ":")))
    print(f"Wrote {len(features)} districts to {OUT.relative_to(BACKEND)}")


if __name__ == "__main__":
    main()
