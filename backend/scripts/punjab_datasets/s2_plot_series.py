"""Load the cached Sentinel-2 plot samples (sample_s2_plots.py) as per-plot observation series.

Each plot's scenes go through the app's own steps: scene acceptance (sentinel2_service._evaluate_scenes:
Cloud Score+ published, >= 50% of the plot's inner square clear), same-day tile merging and haze-dip flags
(s2_cleaning). Canopy class shares are per date over the whole plot, weighted by clear pixels when two tiles
cover the same date.
"""
from __future__ import annotations

import gzip
import json
import pathlib
import sys
from collections import defaultdict
from typing import Any, Dict, List

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from app.services.gee.s2_cleaning import flag_outliers, merge_same_day  # noqa: E402
from app.services.gee.sentinel2_service import _evaluate_scenes  # noqa: E402
from data_processing import cache_dir  # noqa: E402

OUT = cache_dir() / "s2_plots"
CLASS_BANDS = ["dense_canopy", "sparse_canopy", "bare_soil", "water", "other"]


def load_plots() -> Dict[str, Any]:
    return json.loads((OUT / "plots.json").read_text())


def load_series() -> Dict[str, Dict[str, Any]]:
    """plot_id -> {"plot": {...}, "observations": [...], "classes": {date: {...}}, "scenes": {date: [...]}, "retrieved": ...}"""
    info = load_plots()
    plots = {p["plot_id"]: p for p in info["plots"]}
    raw: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    retrieved: Dict[str, str] = {}
    for f in sorted(OUT.glob("v2_*.json.gz")):
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            chunk = json.load(fh)
        for r in chunk["rows"]:
            raw[r["pid"]].append(r)
            retrieved[r["pid"]] = max(retrieved.get(r["pid"], ""), chunk["retrieved"])
    out: Dict[str, Dict[str, Any]] = {}
    for pid, rows in raw.items():
        if pid not in plots:
            continue
        feats = [{"properties": {"stats": r, "date": r["date"], "id": r["scene_id"], "tile_cloud_pct": r.get("tile_cloud_pct")}} for r in rows]
        accepted, _diag, _reasons = _evaluate_scenes(feats)
        observations = flag_outliers(merge_same_day(sorted(accepted, key=lambda s: s["date"])))
        classes: Dict[str, Dict[str, Any]] = {}
        scenes: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in rows:
            scenes[r["date"]].append({"scene_id": r["scene_id"], "tile_cloud_pct": r.get("tile_cloud_pct")})
            n = r.get("dense_canopy_count") or 0
            if not n:
                continue
            c = classes.setdefault(r["date"], {"valid": 0.0, "valid_max": 0, "total": 0.0, **{b: 0.0 for b in CLASS_BANDS}})
            c["valid_max"] = max(c["valid_max"], int(n))
            for b in CLASS_BANDS:
                c[b] += (r.get(f"{b}_mean") or 0.0) * n
            c["valid"] += n
            c["total"] = max(c["total"], r.get("plot_total_count") or 0)
        for c in classes.values():
            for b in CLASS_BANDS:
                c[b] = c[b] / c["valid"] * 100.0
        out[pid] = {"plot": plots[pid], "observations": observations, "classes": classes, "scenes": dict(scenes),
                    "retrieved": retrieved[pid]}
    return out
