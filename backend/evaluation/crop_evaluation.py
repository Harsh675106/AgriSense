"""Compare AgriSense crop and sowing-date predictions with field ground truth.

Ground truth = backend/data/crop_ground_truth.csv. Records are split into two tiers:
- verified: checked by a field visit or an official survey (verification_status starts with "verified");
- farmer_reported: entered by the farmer in the app and not checked (useful, but not independent).
A ground-truth record is paired with the prediction for the same field_id whose observation_date is the latest one
on or before the ground-truth observation date (at most MAX_LAG_DAYS earlier).
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from .model_metrics import brier_score, classification_report, regression_errors, reliability_table

MAX_LAG_DAYS = 20
ALIASES = {"paddy": "rice", "rice (paddy)": "rice", "cotton (lint)": "cotton", "american cotton": "cotton", "desi cotton": "cotton",
           "rapeseed & mustard": "mustard", "raya (indian mustard)": "mustard", "gobhi sarson": "mustard", "gram (chickpea)": "gram"}


def norm_crop(name: Optional[str]) -> Optional[str]:
    if not name or not name.strip():
        return None
    n = name.strip().lower()
    return ALIASES.get(n, n)


def tier(record: Dict[str, str]) -> str:
    status = (record.get("verification_status") or "").strip().lower()
    return "verified" if status.startswith("verified") else "farmer_reported"


def _d(v: Optional[str]) -> Optional[date]:
    try:
        return date.fromisoformat(v[:10]) if v else None
    except ValueError:
        return None


def pair(ground_truth: List[Dict[str, str]], predictions: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    by_field: Dict[str, List[Dict[str, str]]] = {}
    for p in predictions:
        by_field.setdefault(p.get("field_id", ""), []).append(p)
    pairs = []
    for g in ground_truth:
        when = _d(g.get("observation_date"))
        cands = [p for p in by_field.get(g.get("field_id", ""), []) if when and _d(p.get("observation_date"))
                 and 0 <= (when - _d(p["observation_date"])).days <= MAX_LAG_DAYS]
        best = max(cands, key=lambda p: p["observation_date"]) if cands else None
        pairs.append({"truth": g, "prediction": best, "tier": tier(g)})
    return pairs


def evaluate(ground_truth: List[Dict[str, str]], predictions: List[Dict[str, str]]) -> Dict[str, Any]:
    pairs = pair(ground_truth, predictions)
    out: Dict[str, Any] = {"ground_truth_records": len(ground_truth),
                           "by_tier": {t: sum(1 for p in pairs if p["tier"] == t) for t in ("verified", "farmer_reported")},
                           "paired_with_prediction": sum(1 for p in pairs if p["prediction"]),
                           "max_lag_days": MAX_LAG_DAYS, "crop_type": {}, "sowing_date": {}}
    for t in ("verified", "farmer_reported"):
        rows = [p for p in pairs if p["tier"] == t and p["prediction"]]
        crop_rows = [p for p in rows if norm_crop(p["truth"].get("crop_name")) and norm_crop(p["prediction"].get("reported_crop"))]
        y_true = [norm_crop(p["truth"]["crop_name"]) for p in crop_rows]
        y_pred = [norm_crop(p["prediction"]["reported_crop"]) for p in crop_rows]
        probs, hits = [], []
        for p, yt, yp in zip(crop_rows, y_true, y_pred):
            try:
                prob = float(p["prediction"].get("reported_crop_probability") or "")
            except ValueError:
                continue
            probs.append(prob)
            hits.append(int(yt == yp))
        out["crop_type"][t] = {
            **(classification_report(y_true, y_pred) if crop_rows else {"n": 0, "accuracy": None, "meaningful": False}),
            "brier_score": brier_score(probs, hits), "reliability": reliability_table(probs, hits) if probs else [],
            "records_without_crop_name": sum(1 for p in rows if not norm_crop(p["truth"].get("crop_name"))),
        }
        errors = []
        for p in rows:
            sown, greenup = _d(p["truth"].get("sowing_date")), _d(p["prediction"].get("greenup_date"))
            if sown and greenup:
                errors.append((greenup - sown).days)
        out["sowing_date"][t] = {**regression_errors(errors), "definition": "satellite green-up start minus reported sowing date, days"}
    return out
