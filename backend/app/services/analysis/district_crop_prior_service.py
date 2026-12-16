"""District crop-share priors for Punjab from official area statistics.

Data (built by scripts/punjab_crop_stats/build_punjab_crop_dataset.py):
  data/punjab_crop_priors.json      P(crop label | district, season), 2015-16 .. 2024-25,
                                    from DES/UPAg district Area-Production-Yield statistics
  data/punjab_districts.geojson     district polygons (geoBoundaries IND ADM2, 2021, ODbL)

The shares say how common each crop is in the field's district and season. They are the prior
in the Bayesian crop estimate (services/crop/crop_type.py); satellite evidence about the field
itself updates them.
"""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry
from shapely import wkt

logger = logging.getLogger("agrisense.analysis.district_prior")

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
PRIORS_PATH = DATA_DIR / "punjab_crop_priors.json"
DISTRICTS_PATH = DATA_DIR / "punjab_districts.geojson"
STATS_CSV_PATH = DATA_DIR / "punjab_crop_area_2014_2025.csv"

# Fields whose centroid is outside every district polygon (simplified borders) but within
# this distance of one are assigned to the nearest district; beyond it the field is outside
# the area AgriSense supports.
NEAREST_DISTRICT_MAX_DEG = 0.05   # ~5 km


@lru_cache(maxsize=1)
def _load_priors() -> Dict[str, Any]:
    return json.loads(PRIORS_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _load_districts() -> List[Tuple[str, BaseGeometry]]:
    data = json.loads(DISTRICTS_PATH.read_text(encoding="utf-8"))
    return [(f["properties"]["district"], shape(f["geometry"])) for f in data["features"]]


def _as_geometry(geometry: Any) -> BaseGeometry:
    if isinstance(geometry, str):
        return wkt.loads(geometry)
    if isinstance(geometry, dict):
        if geometry.get("type") == "Feature":
            geometry = geometry.get("geometry") or {}
        return shape(geometry)
    raise ValueError("AOI geometry must be GeoJSON or WKT.")


class DistrictCropPriorService:
    SOURCE = "district_crop_prior"

    @staticmethod
    def data_files() -> Dict[str, str]:
        # File names only: server paths are not shown to users
        return {
            "priors": PRIORS_PATH.name,
            "statistics_csv": STATS_CSV_PATH.name,
            "district_boundaries": DISTRICTS_PATH.name,
            "sources": "DES APY (data.desagri.gov.in), UPAg (DA&FW), geoBoundaries 2021",
        }

    @classmethod
    def lookup_district(cls, geometry: Any) -> Dict[str, Any]:
        point = _as_geometry(geometry).centroid
        districts = _load_districts()
        for name, polygon in districts:
            if polygon.contains(point):
                return {"district": name, "method": "centroid_within_district", "distance_deg": 0.0}
        name, polygon = min(districts, key=lambda item: item[1].distance(point))
        distance = polygon.distance(point)
        if distance <= NEAREST_DISTRICT_MAX_DEG:
            return {"district": name, "method": "nearest_district", "distance_deg": round(distance, 4)}
        return {"district": None, "method": "outside_punjab_districts", "distance_deg": round(distance, 4)}

    @classmethod
    def distribution(cls, district: str, season: str) -> Optional[Dict[str, Any]]:
        """Recent 3-year area share of each crop label in this district and season, or None if not covered."""
        if season not in ("Kharif", "Rabi"):
            return None
        entry = _load_priors()["districts"].get(district, {}).get(season)
        if entry is None:
            return None
        labels = entry["labels"]
        shares = {
            label: (stats["share_recent_3yr"] if stats.get("share_recent_3yr") is not None else stats["share_10yr_mean"])
            for label, stats in labels.items()
        }
        total = sum(shares.values()) or 1.0
        shares = {label: round(v / total, 4) for label, v in shares.items() if v > 0}
        return {
            "district": district,
            "season": season,
            "shares": dict(sorted(shares.items(), key=lambda kv: -kv[1])),
            "years": _load_priors()["recent_years"],
            "top_crops_recent_3yr": entry.get("top_crops_recent_3yr", []),
            "data_source": "DES/UPAg district crop area statistics (Ministry of Agriculture & Farmers Welfare)",
            "coverage_note": "Covers field crops reported in official statistics; fodder, potato, vegetables and fruit are not included.",
        }
