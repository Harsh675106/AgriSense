"""District crop-share priors for Punjab from official area statistics.

Replaces the synthetic CSV signals (punjab_gee_5000_advanced_records.csv) in crop fusion.

Data (built by scripts/punjab_crop_stats/build_punjab_crop_dataset.py):
  data/punjab_crop_priors.json      P(crop label | district, season), 2015-16 .. 2024-25,
                                    from DES/UPAg district Area-Production-Yield statistics
  data/punjab_districts.geojson     district polygons (geoBoundaries IND ADM2, 2021, ODbL)

The prior says how common each crop is in the field's district and season. It is not
evidence about the field itself, so it votes with a lower weight than satellite phenology.
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime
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

STATE_KEY = "Punjab"
# Fields whose centroid is outside every district polygon (simplified borders) but within
# this distance of one are assigned to the nearest district; beyond it the state prior is used.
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


def _parse_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def infer_season(peak_date: Optional[str], start_date: Optional[str], end_date: Optional[str]) -> Tuple[str, str]:
    """Return (season, basis) for the analysis window.

    The NDVI peak month decides when it is unambiguous (Jun-Oct Kharif, Dec-Apr Rabi, matching
    the phenology rules). Otherwise the middle of the analysis window decides
    (May-Oct Kharif, Nov-Apr Rabi).
    """
    peak = _parse_date(peak_date)
    if peak:
        if 6 <= peak.month <= 10:
            return "Kharif", f"NDVI peak on {peak.isoformat()}"
        if peak.month in (12, 1, 2, 3, 4):
            return "Rabi", f"NDVI peak on {peak.isoformat()}"
    start, end = _parse_date(start_date), _parse_date(end_date)
    if start and end:
        mid = start + (end - start) / 2
    else:
        mid = end or start or date.today()
    season = "Kharif" if 5 <= mid.month <= 10 else "Rabi"
    return season, f"middle of analysis window ({mid.isoformat()})"


class DistrictCropPriorService:
    SOURCE = "district_crop_prior"

    @staticmethod
    def data_files() -> Dict[str, str]:
        return {
            "priors": PRIORS_PATH.as_posix(),
            "statistics_csv": STATS_CSV_PATH.as_posix(),
            "district_boundaries": DISTRICTS_PATH.as_posix(),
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
    def predict(
        cls,
        geometry: Any,
        *,
        peak_date: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        season, season_basis = infer_season(peak_date, start_date, end_date)
        try:
            priors = _load_priors()
            lookup = cls.lookup_district(geometry)
        except (OSError, ValueError, KeyError) as exc:
            logger.warning("District crop prior unavailable: %s", exc)
            return {"label": "Unknown", "confidence": 0.0, "source": cls.SOURCE, "season": season,
                    "season_basis": season_basis, "status": "unavailable", "message": str(exc)}

        district = lookup["district"]
        level = "district"
        entry = priors["districts"].get(district or "", {}).get(season)
        if entry is None:
            level = "state"
            entry = priors["districts"][STATE_KEY][season]

        labels = entry["labels"]
        distribution = {
            label: (stats["share_recent_3yr"] if stats.get("share_recent_3yr") is not None else stats["share_10yr_mean"])
            for label, stats in labels.items()
        }
        total = sum(distribution.values()) or 1.0
        distribution = {label: round(share / total, 4) for label, share in distribution.items() if share > 0}
        top_label = max(distribution, key=distribution.get)
        result = {
            "label": top_label,
            "confidence": distribution[top_label],
            "source": cls.SOURCE,
            "distribution": distribution,
            "district": district or STATE_KEY,
            "prior_level": level,
            "district_lookup": lookup,
            "season": season,
            "season_basis": season_basis,
            "trend_pp_per_year": {label: stats["trend_pp_per_year"] for label, stats in labels.items()},
            "share_10yr_mean": {label: stats["share_10yr_mean"] for label, stats in labels.items()},
            "years": entry["years"],
            "top_crops_recent_3yr": entry.get("top_crops_recent_3yr", []),
            "data_source": "DES/UPAg district APY statistics (Ministry of Agriculture & Farmers Welfare)",
        }
        print(
            f"[District Crop Prior] {result['district']} ({level}) {season}: "
            + ", ".join(f"{k} {v:.0%}" for k, v in sorted(distribution.items(), key=lambda kv: -kv[1])[:3]),
            flush=True,
        )
        return result
