"""Punjab's 23 districts: canonical names, AgriSense district codes, spellings and boundary history.

Statistics published for older years use the district boundaries of that year. A parent district's
figures before a split include the area that later became a new district, so its series is NOT on
one boundary across the split. `boundary_version()` labels every record with the boundary it was
published on, and nothing is re-allocated between districts.

District codes: `PB-XXX` is this dataset's own stable code (a mnemonic, not an official code). The
official Local Government Directory (LGD) and Census 2011 codes, where verified, are in
`backend/data/punjab_districts.csv` (built by scripts/punjab_datasets/build_districts.py).

Boundaries for point lookups come from geoBoundaries IND ADM2 (2021), which predates Malerkotla
(created June 2021 from Sangrur), so a point in Malerkotla is reported as Sangrur with a note.
"""
from __future__ import annotations

import functools
import json
from typing import Any, Dict, List, Optional, Tuple

from data_processing import BACKEND_DIR

# canonical name -> AgriSense code, year formed (None = before 1992) and parent district(s)
DISTRICTS: Dict[str, Dict[str, Any]] = {
    "Amritsar": {"code": "PB-AMR", "formed": None, "parents": []},
    "Barnala": {"code": "PB-BNL", "formed": 2006, "parents": ["Sangrur"]},
    "Bathinda": {"code": "PB-BTI", "formed": None, "parents": []},
    "Faridkot": {"code": "PB-FDK", "formed": None, "parents": []},
    "Fatehgarh Sahib": {"code": "PB-FGS", "formed": 1992, "parents": ["Patiala", "Rupnagar", "Ludhiana"]},
    "Fazilka": {"code": "PB-FZK", "formed": 2011, "parents": ["Ferozepur"]},
    "Ferozepur": {"code": "PB-FZR", "formed": None, "parents": []},
    "Gurdaspur": {"code": "PB-GSP", "formed": None, "parents": []},
    "Hoshiarpur": {"code": "PB-HSP", "formed": None, "parents": []},
    "Jalandhar": {"code": "PB-JAL", "formed": None, "parents": []},
    "Kapurthala": {"code": "PB-KPT", "formed": None, "parents": []},
    "Ludhiana": {"code": "PB-LDH", "formed": None, "parents": []},
    "Malerkotla": {"code": "PB-MLK", "formed": 2021, "parents": ["Sangrur"]},
    "Mansa": {"code": "PB-MNS", "formed": 1992, "parents": ["Bathinda"]},
    "Moga": {"code": "PB-MOG", "formed": 1995, "parents": ["Faridkot"]},
    "Pathankot": {"code": "PB-PTK", "formed": 2011, "parents": ["Gurdaspur"]},
    "Patiala": {"code": "PB-PTA", "formed": None, "parents": []},
    "Rupnagar": {"code": "PB-RPR", "formed": None, "parents": []},
    "Sahibzada Ajit Singh Nagar": {"code": "PB-SAS", "formed": 2006, "parents": ["Rupnagar", "Patiala"]},
    "Sangrur": {"code": "PB-SGR", "formed": None, "parents": []},
    "Shahid Bhagat Singh Nagar": {"code": "PB-SBS", "formed": 1995, "parents": ["Jalandhar", "Hoshiarpur"]},
    "Sri Muktsar Sahib": {"code": "PB-MKS", "formed": 1995, "parents": ["Faridkot"]},
    "Tarn Taran": {"code": "PB-TTN", "formed": 2006, "parents": ["Amritsar"]},
}
CODES = {name: info["code"] for name, info in DISTRICTS.items()}
NAMES_BY_CODE = {code: name for name, code in CODES.items()}

ALIASES: Dict[str, str] = {
    # lower-case spelling as found in sources -> canonical
    "firozpur": "Ferozepur", "firozepur": "Ferozepur", "ferozpur": "Ferozepur", "ferozepore": "Ferozepur",
    "muktsar": "Sri Muktsar Sahib", "sri muktsar": "Sri Muktsar Sahib", "shri muktsar sahib": "Sri Muktsar Sahib",
    "nawanshahr": "Shahid Bhagat Singh Nagar", "nawan shahr": "Shahid Bhagat Singh Nagar", "sbs nagar": "Shahid Bhagat Singh Nagar",
    "shaheed bhagat singh nagar": "Shahid Bhagat Singh Nagar",
    "s.a.s nagar": "Sahibzada Ajit Singh Nagar", "s.a.s. nagar": "Sahibzada Ajit Singh Nagar", "sas nagar": "Sahibzada Ajit Singh Nagar",
    "mohali": "Sahibzada Ajit Singh Nagar", "sahibzada ajit singh nagar (mohali)": "Sahibzada Ajit Singh Nagar",
    "ropar": "Rupnagar", "roopnagar": "Rupnagar", "bhatinda": "Bathinda", "tarntaran": "Tarn Taran",
    "fatehgarh": "Fatehgarh Sahib", "maler kotla": "Malerkotla", "malerkotla": "Malerkotla",
}

# Child districts whose creation changed a parent's boundary: parent -> [(child, year formed)]
SPLITS: Dict[str, List[Tuple[str, int]]] = {}
for _name, _info in DISTRICTS.items():
    for _parent in _info["parents"]:
        if _info["formed"]:
            SPLITS.setdefault(_parent, []).append((_name, _info["formed"]))


class UnknownDistrictError(KeyError):
    pass


def canonical_district(name: Optional[str]) -> str:
    """Canonical district name for any known spelling; raises UnknownDistrictError otherwise."""
    if not name:
        raise UnknownDistrictError("empty district name")
    key = " ".join(str(name).replace(" ", " ").split()).lower()
    for canonical in DISTRICTS:
        if canonical.lower() == key:
            return canonical
    if key in ALIASES:
        return ALIASES[key]
    raise UnknownDistrictError(f"Unknown Punjab district name: {name!r}")


def is_district(name: Optional[str]) -> bool:
    try:
        canonical_district(name)
        return True
    except UnknownDistrictError:
        return False


def district_code(name: str) -> str:
    return CODES[canonical_district(name)]


def boundary_version(district: str, first_year_with_own_data: Dict[str, int], year_start: int) -> str:
    """Label of the boundary a district's figure for agricultural year `year_start` (e.g. 2005 for 2005-06) was published on.

    `first_year_with_own_data` maps a child district to the first agricultural year in which the source
    reports it separately; until then its area is inside the parent's figure.
    """
    district = canonical_district(district)
    info = DISTRICTS[district]
    included = [child for child, _ in SPLITS.get(district, []) if year_start < first_year_with_own_data.get(child, 10**4)]
    if included:
        return f"{district} as published before the split; includes the area of later {', '.join(sorted(included))}"
    if info["formed"]:
        return f"{district} (district formed {info['formed']}; own figures)"
    later = [child for child, _ in SPLITS.get(district, [])]
    if later:
        return f"{district} after the creation of {', '.join(sorted(later))}"
    return f"{district} (boundary unchanged since 1992)"


@functools.lru_cache(maxsize=1)
def _polygons():
    from shapely.geometry import shape
    data = json.loads((BACKEND_DIR / "data" / "punjab_districts.geojson").read_text(encoding="utf-8"))
    return [(f["properties"]["district"], shape(f["geometry"])) for f in data["features"]]


def district_at(lon: float, lat: float, max_distance_deg: float = 0.05) -> Optional[str]:
    """District polygon (geoBoundaries 2021, 22 districts) containing a point; nearest within ~5 km; else None."""
    from shapely.geometry import Point
    point = Point(lon, lat)
    best, best_d = None, None
    for name, poly in _polygons():
        if poly.contains(point):
            return name
        d = poly.distance(point)
        if best_d is None or d < best_d:
            best, best_d = name, d
    return best if best_d is not None and best_d <= max_distance_deg else None


def district_points() -> Dict[str, Dict[str, Any]]:
    """One point per district for point datasets (weather): the polygon centroid when it falls inside the
    polygon, otherwise a representative interior point. Malerkotla has no polygon in the 2021 boundary set;
    its point is Malerkotla town (approximate, 30.531 N 75.880 E), which lies inside the Sangrur polygon."""
    out: Dict[str, Dict[str, Any]] = {}
    for name, poly in _polygons():
        c = poly.centroid
        p = c if poly.contains(c) else poly.representative_point()
        out[name] = {"lat": round(p.y, 4), "lon": round(p.x, 4),
                     "point_basis": "district polygon centroid" if p is c else "interior point of district polygon"}
    out["Malerkotla"] = {"lat": 30.531, "lon": 75.880, "point_basis": "Malerkotla town (approximate; no 2021 polygon for this district)"}
    return dict(sorted(out.items()))
