"""Write backend/data/model_evaluation_report.json.

Usage (from backend/): python -m evaluation.run_evaluation

Accuracy needs field-verified crops and stages. When fewer than MIN_SAMPLES_FOR_VALIDATION verified records can be
paired with predictions, the report says "not validated" and gives only internal consistency checks of the
prediction history (how stable and how complete the predictions are), which are not accuracy.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List

from data_processing import datasets_dir
from data_processing.data_cleaning import read_csv

from . import crop_evaluation, growth_stage_evaluation
from .model_metrics import MIN_SAMPLES_FOR_VALIDATION

MODEL_VERSION = "agrisense-2026.12 (crop cycles + Bayes crop type + PAU calendar)"


def _load(name: str) -> List[Dict[str, str]]:
    path = datasets_dir() / name
    return read_csv(path) if path.exists() else []


def internal_consistency(predictions: List[Dict[str, str]]) -> Dict[str, Any]:
    """Behaviour of the predictions on the sample plots. These are checks of the method, not of its accuracy."""
    if not predictions:
        return {"available": False, "reason": "crop_prediction_history.csv is missing or empty"}
    n = len(predictions)
    status = Counter(p.get("crop_identification_status") or "missing" for p in predictions)
    reported = sum(1 for p in predictions if p.get("reported_crop"))
    probable = [p for p in predictions if p.get("predicted_crop")]
    agree = sum(1 for p in probable if crop_evaluation.norm_crop(p["predicted_crop"]) == crop_evaluation.norm_crop(p.get("expected_crop")))
    # stability: within one crop cycle (same plot and green-up date), how often the reported crop changes between dates
    by_cycle: Dict[tuple, List[Dict[str, str]]] = defaultdict(list)
    for p in predictions:
        if p.get("greenup_date"):
            by_cycle[(p["field_id"], p["greenup_date"])].append(p)
    steps = changes = 0
    for rows in by_cycle.values():
        rows.sort(key=lambda r: r["observation_date"])
        for a, b in zip(rows, rows[1:]):
            if a.get("reported_crop") and b.get("reported_crop"):
                steps += 1
                changes += a["reported_crop"] != b["reported_crop"]
    basis = Counter(p.get("reported_crop_basis") or "none" for p in predictions)
    return {
        "available": True, "plots": len({p["field_id"] for p in predictions}), "predictions": n,
        "dates": {"first": min(p["observation_date"] for p in predictions), "last": max(p["observation_date"] for p in predictions)},
        "status_counts": dict(status.most_common()),
        "reported_crop_basis_counts": dict(basis.most_common()),
        "share_with_a_reported_crop_pct": round(reported / n * 100, 1),
        "share_satellite_probable_pct": round(len(probable) / n * 100, 1),
        "satellite_probable_agrees_with_district_expectation_pct": round(agree / len(probable) * 100, 1) if probable else None,
        "reported_crop_changes_within_a_cycle_pct": round(changes / steps * 100, 1) if steps else None,
        "note": "Sample plots are 70 m squares on ESA WorldCover cropland, not farm fields, and have no field-verified crop. "
                "Agreement with the district expectation is partly built in (the district share is the prior), so it is not accuracy.",
    }


def build_report() -> Dict[str, Any]:
    truth = _load("crop_ground_truth.csv")
    predictions = _load("crop_prediction_history.csv")
    crop = crop_evaluation.evaluate(truth, predictions)
    stage = growth_stage_evaluation.evaluate(truth, predictions)
    verified_pairs = crop["crop_type"].get("verified", {}).get("n", 0)
    validated = verified_pairs >= MIN_SAMPLES_FOR_VALIDATION
    summary = (
        f"Validated on {verified_pairs} field-verified records." if validated else
        f"Not validated. There are {len(truth)} ground-truth record(s) ({crop['by_tier']['verified']} field-verified, "
        f"{crop['by_tier']['farmer_reported']} farmer-reported), and at least {MIN_SAMPLES_FOR_VALIDATION} field-verified records "
        "paired with predictions are needed before an accuracy figure means anything. Until then the crop shown in the app is a "
        "labelled best estimate (farmer entry, satellite evidence, district statistics or the PAU calendar) with its basis and "
        "confidence, and no accuracy percentage is claimed."
    )
    return {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model_version": MODEL_VERSION,
        "validation_status": "validated" if validated else "not validated",
        "minimum_verified_records": MIN_SAMPLES_FOR_VALIDATION,
        "summary": summary,
        "ground_truth": {"records": len(truth), **crop["by_tier"], "paired_with_prediction": crop["paired_with_prediction"],
                         "pairing_rule": f"same field_id, latest prediction on or before the observation date (≤ {crop['max_lag_days']} days)"},
        "crop_type": crop["crop_type"],
        "sowing_date": crop["sowing_date"],
        "growth_stage": stage,
        "internal_consistency": internal_consistency(predictions),
        "anecdotal": [
            "On 16 Dec 2026 the app's satellite green-up date for field FLD-2026-000001 (Ludhiana) was 24 Nov 2026, the sowing date "
            "the farmer entered. One field is an example, not a validation; it is not in the metrics because the prediction history "
            "covers the sample plots, not app fields."
        ],
        "what_is_needed": [
            "Field-visit records (crop, sowing date, stage on a date) for at least 30 fields, ideally 100+ across districts and both seasons.",
            "Farmer confirmations collected in the app (Farm details form) can be exported to crop_ground_truth.csv; they count as "
            "farmer-reported, not verified, unless a field visit checks them.",
            "Re-run: python -m evaluation.run_evaluation (from backend/).",
        ],
        "metrics_computed_when_data_exist": ["confusion matrix", "accuracy", "precision / recall / F1 per crop (macro and weighted)",
                                             "sowing-date MAE / RMSE / bias (days)", "growth-stage accuracy",
                                             "Brier score and reliability table of the crop probability"],
    }


def main() -> None:
    report = build_report()
    target = datasets_dir() / "model_evaluation_report.json"
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{target}: {report['validation_status']}")
    print(report["summary"])


if __name__ == "__main__":
    main()
