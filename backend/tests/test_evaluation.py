"""Evaluation metrics and the not-validated rule (offline)."""
import math

from evaluation import crop_evaluation, growth_stage_evaluation
from evaluation.model_metrics import (MIN_SAMPLES_FOR_VALIDATION, brier_score, classification_report, confusion_matrix,
                                      regression_errors, reliability_table)
from evaluation.run_evaluation import internal_consistency


def test_confusion_matrix_and_scores_match_hand_counts():
    y_true = ["wheat", "wheat", "wheat", "mustard", "mustard", "rice"]
    y_pred = ["wheat", "wheat", "mustard", "mustard", "wheat", "rice"]
    cm = confusion_matrix(y_true, y_pred)
    assert cm["labels"] == ["mustard", "rice", "wheat"]
    assert cm["matrix"] == [[1, 0, 1], [0, 1, 0], [1, 0, 2]]
    rep = classification_report(y_true, y_pred)
    assert rep["accuracy"] == round(4 / 6, 4)
    assert rep["per_class"]["wheat"] == {"precision": round(2 / 3, 4), "recall": round(2 / 3, 4), "f1": round(2 / 3, 4), "support": 3}
    assert rep["per_class"]["rice"]["f1"] == 1.0
    assert rep["meaningful"] is False          # 6 < 30 samples


def test_a_class_never_predicted_has_no_precision_not_zero():
    rep = classification_report(["a", "b"], ["a", "a"])
    assert rep["per_class"]["b"]["precision"] is None
    assert rep["per_class"]["b"]["recall"] == 0.0


def test_regression_errors_and_empty_input():
    r = regression_errors([2, -2, 4])
    assert r["mae"] == round(8 / 3, 4) and r["rmse"] == round(math.sqrt(24 / 3), 4) and r["bias"] == round(4 / 3, 4)
    assert regression_errors([]) == {"n": 0, "mae": None, "rmse": None, "bias": None, "meaningful": False}


def test_brier_and_reliability():
    assert brier_score([1.0, 0.0], [1, 0]) == 0.0
    assert brier_score([0.8, 0.6], [1, 0]) == round((0.04 + 0.36) / 2, 4)
    assert brier_score([], []) is None
    table = reliability_table([0.95, 0.9, 0.1], [1, 0, 0], bins=5)
    top = table[-1]
    assert top["n"] == 2 and top["observed_rate"] == 0.5


def _gt(**kw):
    base = {"field_id": "F1", "crop_name": "Wheat", "sowing_date": "2026-11-10", "observation_date": "2026-12-10",
            "verification_status": "verified: field visit", "observed_growth_stage": "Tillering"}
    return {**base, **kw}


def _pred(**kw):
    base = {"field_id": "F1", "observation_date": "2026-12-05", "reported_crop": "Wheat", "reported_crop_probability": "0.9",
            "greenup_date": "2026-11-14", "expected_growth_stage": "Tillering (PAU calendar for wheat, day 21 since green-up)"}
    return {**base, **kw}


def test_crop_evaluation_pairs_by_field_and_date_and_splits_tiers():
    truth = [_gt(), _gt(field_id="F2", verification_status="unverified: farmer entry", crop_name="Paddy")]
    preds = [_pred(), _pred(field_id="F2", reported_crop="Rice"), _pred(observation_date="2026-12-20", reported_crop="Mustard")]
    out = crop_evaluation.evaluate(truth, preds)
    assert out["by_tier"] == {"verified": 1, "farmer_reported": 1}
    assert out["crop_type"]["verified"]["accuracy"] == 1.0           # the later (after observation) prediction is not used
    assert out["crop_type"]["farmer_reported"]["accuracy"] == 1.0    # Paddy == Rice
    assert out["sowing_date"]["verified"]["mae"] == 4.0
    stage = growth_stage_evaluation.evaluate(truth, preds)
    assert stage["verified"]["accuracy"] == 1.0


def test_prediction_too_old_is_not_paired():
    out = crop_evaluation.evaluate([_gt()], [_pred(observation_date="2026-10-01")])
    assert out["paired_with_prediction"] == 0
    assert out["crop_type"]["verified"]["n"] == 0 and out["crop_type"]["verified"]["accuracy"] is None


def test_internal_consistency_counts_changes_within_a_cycle():
    preds = [_pred(observation_date=d, reported_crop=c, crop_identification_status="estimated", predicted_crop="",
                   expected_crop="Wheat", reported_crop_basis="district_statistics")
             for d, c in [("2026-12-01", "Wheat"), ("2026-12-05", "Wheat"), ("2026-12-09", "Gram")]]
    out = internal_consistency(preds)
    assert out["reported_crop_changes_within_a_cycle_pct"] == 50.0
    assert out["share_with_a_reported_crop_pct"] == 100.0
    assert MIN_SAMPLES_FOR_VALIDATION >= 30
