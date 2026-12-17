"""Compare the reported growth stage with a stage observed in the field (crop_ground_truth.observed_growth_stage)."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from .crop_evaluation import pair
from .model_metrics import classification_report


def norm_stage(name: Optional[str]) -> Optional[str]:
    """Stage names are compared without parenthetical notes ("Tillering (PAU calendar ...)" -> "tillering")."""
    if not name or not name.strip():
        return None
    return re.sub(r"\s*\(.*?\)\s*", " ", name).strip().lower() or None


def evaluate(ground_truth: List[Dict[str, str]], predictions: List[Dict[str, str]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    pairs = [p for p in pair(ground_truth, predictions) if p["prediction"]]
    for t in ("verified", "farmer_reported"):
        rows = [p for p in pairs if p["tier"] == t and norm_stage(p["truth"].get("observed_growth_stage"))]
        y_true, y_pred = [], []
        for p in rows:
            pred = norm_stage(p["prediction"].get("expected_growth_stage")) or norm_stage(p["prediction"].get("detected_growth_stage"))
            if pred:
                y_true.append(norm_stage(p["truth"]["observed_growth_stage"]))
                y_pred.append(pred)
        out[t] = classification_report(y_true, y_pred) if y_true else {"n": 0, "accuracy": None, "meaningful": False}
    return out
