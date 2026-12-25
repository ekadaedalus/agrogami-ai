"""Pure binary-classification metrics. Positive class = default (label 1).

Undefined quantities (precision with nobody flagged, specificity with no negatives, AUC with one
class) are None, never 0: an undefined ratio is unknown, not a bad score.
"""
from typing import Sequence
import numpy as np

METRIC_NAMES = ("accuracy", "precision", "recall", "specificity", "f1", "error_rate", "roc_auc", "brier")
LOWER_IS_BETTER = frozenset({"error_rate", "brier", "log_loss", "ece"})


def _arrays(labels: Sequence[int], scores: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    y = np.asarray(labels, dtype=int)
    s = np.asarray(scores, dtype=float)
    if y.ndim != 1 or s.shape != y.shape or not len(y):
        raise ValueError("aligned non-empty labels and scores required")
    if not set(np.unique(y).tolist()) <= {0, 1}:
        raise ValueError("binary labels required")
    if not np.isfinite(s).all():
        raise ValueError("finite scores required")
    return y, s


def youden_threshold(labels: Sequence[int], scores: Sequence[float]) -> dict:
    """Threshold maximising Youden's J = TPR - FPR; flag (predict default) when score >= threshold.

    Candidates are the distinct observed scores. Ties in J go to the highest threshold (fewest flags).
    """
    y, s = _arrays(labels, scores)
    positives, negatives = int(y.sum()), int((1 - y).sum())
    if not positives or not negatives:
        raise ValueError("both classes required to choose a threshold")
    candidates = np.unique(s)[::-1]  # descending
    order = np.argsort(-s, kind="stable")
    sorted_scores, sorted_labels = s[order], y[order]
    best, best_key = None, None
    for threshold in candidates:
        flagged = sorted_scores >= threshold
        tp, fp = int(sorted_labels[flagged].sum()), int((1 - sorted_labels[flagged]).sum())
        # Compare J exactly in integers (J * P * N) so float rounding never decides a tie.
        key = tp * negatives - fp * positives
        if best_key is None or key > best_key:
            best_key = key
            best = {"threshold": float(threshold), "j": tp / positives - fp / negatives,
                    "tpr": tp / positives, "fpr": fp / negatives}
    return best


def confusion(labels: Sequence[int], scores: Sequence[float], threshold: float) -> dict:
    y, s = _arrays(labels, scores)
    flagged = s >= threshold
    return {"tp": int((flagged & (y == 1)).sum()), "fp": int((flagged & (y == 0)).sum()),
            "tn": int((~flagged & (y == 0)).sum()), "fn": int((~flagged & (y == 1)).sum())}


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def roc_auc(labels: Sequence[int], scores: Sequence[float]) -> float | None:
    from sklearn.metrics import roc_auc_score
    y, s = _arrays(labels, scores)
    return float(roc_auc_score(y, s)) if len(set(y.tolist())) == 2 else None


def brier(labels: Sequence[int], probabilities: Sequence[float]) -> float:
    y, p = _arrays(labels, probabilities)
    if (p < 0).any() or (p > 1).any():
        raise ValueError("probabilities in [0,1] required")
    return float(np.mean((p - y) ** 2))


def log_loss(labels: Sequence[int], probabilities: Sequence[float], eps: float = 1e-15) -> float:
    y, p = _arrays(labels, probabilities)
    p = np.clip(p, eps, 1 - eps)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def expected_calibration_error(labels: Sequence[int], probabilities: Sequence[float], bins: int = 10) -> float:
    """Count-weighted mean |mean probability - observed rate| over equal-width bins on [0,1]."""
    y, p = _arrays(labels, probabilities)
    if bins < 1:
        raise ValueError("at least one bin required")
    index = np.minimum((p * bins).astype(int), bins - 1)
    total = 0.0
    for b in range(bins):
        selected = index == b
        if selected.any():
            total += selected.sum() * abs(float(p[selected].mean()) - float(y[selected].mean()))
    return total / len(y)


def classification_metrics(labels: Sequence[int], probabilities: Sequence[float] | None, threshold: float,
                           *, flags: Sequence[bool] | None = None) -> dict:
    """Threshold metrics plus ROC-AUC/Brier. `flags` overrides thresholding (used for 'flag nobody')."""
    y = np.asarray(labels, dtype=int)
    if flags is not None:
        flagged = np.asarray(flags, dtype=bool)
        if flagged.shape != y.shape:
            raise ValueError("aligned flags required")
        cm = {"tp": int((flagged & (y == 1)).sum()), "fp": int((flagged & (y == 0)).sum()),
              "tn": int((~flagged & (y == 0)).sum()), "fn": int((~flagged & (y == 1)).sum())}
    else:
        cm = confusion(y, probabilities, threshold)
    tp, fp, tn, fn = cm["tp"], cm["fp"], cm["tn"], cm["fn"]
    n = tp + fp + tn + fn
    f1_denominator = 2 * tp + fp + fn
    return {"accuracy": (tp + tn) / n, "precision": _ratio(tp, tp + fp), "recall": _ratio(tp, tp + fn),
            "specificity": _ratio(tn, tn + fp), "f1": _ratio(2 * tp, f1_denominator),
            "error_rate": (fp + fn) / n,
            "roc_auc": roc_auc(y, probabilities) if probabilities is not None else None,
            "brier": brier(y, probabilities) if probabilities is not None else None,
            "confusion": cm, "flagged_share": (tp + fp) / n}


def mean_sd(values: Sequence[float | None]) -> dict:
    """Mean and SAMPLE standard deviation (n-1). Any undefined value makes the summary undefined."""
    if not len(values):
        raise ValueError("values required")
    if any(v is None for v in values):
        return {"mean": None, "sd": None, "n": len(values), "undefined_in": sum(v is None for v in values)}
    array = np.asarray(values, dtype=float)
    sd = float(array.std(ddof=1)) if len(array) > 1 else None
    return {"mean": float(array.mean()), "sd": sd, "n": len(values), "undefined_in": 0}


def roc_points(labels: Sequence[int], scores: Sequence[float]) -> dict:
    from sklearn.metrics import roc_curve
    y, s = _arrays(labels, scores)
    fpr, tpr, thresholds = roc_curve(y, s)
    return {"fpr": fpr.tolist(), "tpr": tpr.tolist(),
            "thresholds": [None if not np.isfinite(t) else float(t) for t in thresholds], "auc": roc_auc(y, s)}
