"""Plain-Python evaluation metrics (no scikit-learn needed).

Classification: confusion matrix, accuracy, per-class precision / recall / F1, macro and weighted averages.
Regression (dates as day offsets): MAE, RMSE, bias. Probabilities: Brier score and a reliability (calibration) table.
Every function returns None for a metric it cannot compute (no samples, a zero denominator) rather than 0.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence

MIN_SAMPLES_FOR_VALIDATION = 30      # below this a metric is reported but marked "not meaningful"


def _safe_div(a: float, b: float) -> Optional[float]:
    return a / b if b else None


def confusion_matrix(y_true: Sequence[str], y_pred: Sequence[str], labels: Optional[List[str]] = None) -> Dict[str, Any]:
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred differ in length")
    labels = labels or sorted(set(y_true) | set(y_pred))
    index = {lab: i for i, lab in enumerate(labels)}
    matrix = [[0] * len(labels) for _ in labels]
    for t, p in zip(y_true, y_pred):
        matrix[index[t]][index[p]] += 1
    return {"labels": labels, "matrix": matrix, "rows": "true class", "columns": "predicted class"}


def classification_report(y_true: Sequence[str], y_pred: Sequence[str]) -> Dict[str, Any]:
    n = len(y_true)
    cm = confusion_matrix(y_true, y_pred)
    labels, m = cm["labels"], cm["matrix"]
    per_class = {}
    for i, lab in enumerate(labels):
        tp = m[i][i]
        fp = sum(m[r][i] for r in range(len(labels))) - tp
        fn = sum(m[i]) - tp
        precision = _safe_div(tp, tp + fp)
        recall = _safe_div(tp, tp + fn)
        f1 = (2 * precision * recall / (precision + recall)) if precision is not None and recall is not None and (precision + recall) else None
        per_class[lab] = {"precision": _r(precision), "recall": _r(recall), "f1": _r(f1), "support": tp + fn}

    def avg(key: str, weighted: bool) -> Optional[float]:
        vals = [(v[key], v["support"]) for v in per_class.values() if v[key] is not None and v["support"]]
        if not vals:
            return None
        if weighted:
            return _r(sum(x * w for x, w in vals) / sum(w for _, w in vals))
        return _r(sum(x for x, _ in vals) / len(vals))

    correct = sum(1 for t, p in zip(y_true, y_pred) if t == p)
    return {
        "n": n, "accuracy": _r(_safe_div(correct, n)),
        "macro": {k: avg(k, False) for k in ("precision", "recall", "f1")},
        "weighted": {k: avg(k, True) for k in ("precision", "recall", "f1")},
        "per_class": per_class, "confusion_matrix": cm,
        "meaningful": n >= MIN_SAMPLES_FOR_VALIDATION,
    }


def regression_errors(errors: Sequence[float]) -> Dict[str, Any]:
    """errors = predicted - true (e.g. days)."""
    n = len(errors)
    if not n:
        return {"n": 0, "mae": None, "rmse": None, "bias": None, "meaningful": False}
    return {"n": n, "mae": _r(sum(abs(e) for e in errors) / n), "rmse": _r(math.sqrt(sum(e * e for e in errors) / n)),
            "bias": _r(sum(errors) / n), "meaningful": n >= MIN_SAMPLES_FOR_VALIDATION}


def brier_score(probabilities: Sequence[float], outcomes: Sequence[int]) -> Optional[float]:
    """Mean squared difference between the predicted probability of the predicted class and whether it was right."""
    if not probabilities:
        return None
    return _r(sum((p - o) ** 2 for p, o in zip(probabilities, outcomes)) / len(probabilities))


def reliability_table(probabilities: Sequence[float], outcomes: Sequence[int], bins: int = 5) -> List[Dict[str, Any]]:
    out = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(probabilities) if lo <= p < hi or (b == bins - 1 and p == 1.0)]
        out.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": len(idx),
                    "mean_predicted": _r(sum(probabilities[i] for i in idx) / len(idx)) if idx else None,
                    "observed_rate": _r(sum(outcomes[i] for i in idx) / len(idx)) if idx else None})
    return out


def _r(v: Optional[float], digits: int = 4) -> Optional[float]:
    return None if v is None else round(v, digits)
