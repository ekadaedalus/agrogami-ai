"""Metric and threshold functions behind data/evaluation/report.json (positive class = default)."""
import math
import numpy as np
import pytest
from agrogami.evaluation import metrics as M


def test_youden_picks_max_j_on_distinct_scores():
    labels = [0, 0, 0, 1, 1, 1]
    scores = [0.1, 0.2, 0.6, 0.4, 0.7, 0.9]
    best = M.youden_threshold(labels, scores)
    # threshold 0.4 flags {0.4, 0.6, 0.7, 0.9}: TPR 1, FPR 1/3 -> J 2/3 (0.7: TPR 2/3, FPR 0 -> J 2/3, tie)
    assert best["j"] == pytest.approx(2 / 3)
    assert best["threshold"] == 0.7  # ties go to the highest threshold (fewest flags)
    assert (best["tpr"], best["fpr"]) == (pytest.approx(2 / 3), 0.0)


def test_youden_perfect_separation_and_class_requirement():
    assert M.youden_threshold([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]) == {"threshold": 0.8, "j": 1.0, "tpr": 1.0, "fpr": 0.0}
    with pytest.raises(ValueError):
        M.youden_threshold([0, 0, 0], [0.1, 0.2, 0.3])


def test_confusion_flags_at_or_above_threshold():
    assert M.confusion([1, 0, 1, 0], [0.5, 0.5, 0.49, 0.1], 0.5) == {"tp": 1, "fp": 1, "tn": 1, "fn": 1}


def test_classification_metrics_values():
    labels = [1, 1, 1, 0, 0, 0, 0, 0]
    probs = [0.9, 0.8, 0.2, 0.7, 0.3, 0.1, 0.1, 0.05]
    m = M.classification_metrics(labels, probs, 0.5)
    assert m["confusion"] == {"tp": 2, "fp": 1, "tn": 4, "fn": 1}
    assert m["accuracy"] == pytest.approx(6 / 8)
    assert m["error_rate"] == pytest.approx(2 / 8)
    assert m["precision"] == pytest.approx(2 / 3)
    assert m["recall"] == pytest.approx(2 / 3)
    assert m["specificity"] == pytest.approx(4 / 5)
    assert m["f1"] == pytest.approx(2 / 3)
    assert m["brier"] == pytest.approx(np.mean((np.asarray(probs) - labels) ** 2))
    assert m["roc_auc"] == pytest.approx(13 / 15)


def test_flag_nobody_has_undefined_precision_not_zero():
    labels = [1, 0, 0, 0]
    m = M.classification_metrics(labels, None, 0.0, flags=[False] * 4)
    assert m["precision"] is None and m["roc_auc"] is None and m["brier"] is None
    assert m["recall"] == 0.0 and m["f1"] == 0.0 and m["specificity"] == 1.0 and m["accuracy"] == 0.75


def test_auc_undefined_with_one_class():
    assert M.roc_auc([0, 0, 0], [0.1, 0.2, 0.3]) is None


def test_mean_sd_uses_sample_sd():
    s = M.mean_sd([1.0, 2.0, 3.0, 4.0])
    assert s["mean"] == 2.5 and s["sd"] == pytest.approx(math.sqrt(5 / 3)) and s["n"] == 4
    assert M.mean_sd([0.5, None]) == {"mean": None, "sd": None, "n": 2, "undefined_in": 1}
    assert M.mean_sd([0.5])["sd"] is None


def test_ece_and_log_loss():
    labels = [0, 1, 0, 1]
    probs = [0.05, 0.95, 0.25, 0.25]  # bins 0, 9, 2, 2
    expected = (1 * 0.05 + 1 * 0.05 + 2 * abs(0.25 - 0.5)) / 4
    assert M.expected_calibration_error(labels, probs) == pytest.approx(expected)
    assert M.log_loss([1, 0], [0.8, 0.2]) == pytest.approx(-math.log(0.8))
    assert math.isfinite(M.log_loss([1], [0.0]))  # clipped, not infinite


def test_roc_points_endpoints():
    pts = M.roc_points([0, 1, 0, 1], [0.1, 0.9, 0.4, 0.6])
    assert pts["fpr"][0] == 0 and pts["tpr"][-1] == 1 and pts["fpr"][-1] == 1
    assert pts["thresholds"][0] is None and pts["auc"] == 1.0


def test_inputs_are_validated():
    with pytest.raises(ValueError):
        M.classification_metrics([0, 2], [0.1, 0.2], 0.5)
    with pytest.raises(ValueError):
        M.youden_threshold([0, 1], [0.1, float("nan")])
