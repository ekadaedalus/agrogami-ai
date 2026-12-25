"""Synthetic audit attributes and the audit run on out-of-fold predictions (explicitly SYNTHETIC fixture)."""
import json
import numpy as np
from agrogami.evaluation.fairness_audit import FairnessAudit, assign_groups, run_audit
from agrogami.synthetic.pipeline import REPORT_CAVEAT

N = 400


def population(seed: int = 3) -> dict[str, dict]:
    rng = np.random.default_rng(seed)
    stability = rng.beta(6, 3, N)
    labels = (rng.random(N) < 1 / (1 + np.exp(-(-2 + 3 * (0.66 - stability) / 0.15 / 3)))).astype(int)
    return {f"SYNTHETIC-AUDIT-{i:04d}": {"sample_id": f"SYNTHETIC-AUDIT-{i:04d}", "label": int(labels[i]),
                                         "traits": {"stability": float(stability[i])}} for i in range(N)}


def test_assignment_is_seeded_and_correlated_scenario_follows_stability():
    pop = population()
    first, second = assign_groups(pop, 99), assign_groups(pop, 99)
    assert first == second and assign_groups(pop, 100) != first
    assert {v["gender"] for v in first["independent"].values()} == {"female", "male"}
    rural = [pop[s]["traits"]["stability"] for s, v in first["correlated"].items() if v["area"] == "rural"]
    urban = [pop[s]["traits"]["stability"] for s, v in first["correlated"].items() if v["area"] == "urban"]
    assert np.mean(rural) < np.mean(urban)  # lower stability makes rural more likely
    assert set(first["correlated"][next(iter(pop))]) == {"area"}


def test_audit_uses_fold_thresholds_and_writes_separate_files(tmp_path):
    pop = population()
    data, evaluation = tmp_path / "data", tmp_path / "evaluation"
    data.mkdir(), evaluation.mkdir()
    (data / "population.jsonl").write_text("\n".join(json.dumps(r) for r in pop.values()) + "\n", encoding="utf-8")
    (data / "generation_manifest.json").write_text(json.dumps({"seed": 99}), encoding="utf-8")
    rng = np.random.default_rng(0)
    ids = sorted(pop)
    probability = {s: float(np.clip(0.1 + 0.3 * pop[s]["label"] + rng.normal(0, 0.1), 0.001, 0.999)) for s in ids}
    oof = {"dataset_id": "SYNTHETIC-audit-fixture", "predictions": {"lightgbm": [
        {"sample_id": s, "label": pop[s]["label"], "probability": probability[s], "fold": i % 5} for i, s in enumerate(ids)]}}
    report = {"dataset_id": "SYNTHETIC-audit-fixture", "cross_validation": {"folds": {"lightgbm": [
        {"fold": f, "threshold": 0.25 + 0.01 * f} for f in range(5)]}}}
    (evaluation / "oof_predictions.json").write_text(json.dumps(oof), encoding="utf-8")
    (evaluation / "report.json").write_text(json.dumps(report), encoding="utf-8")
    _, audit = run_audit(data, evaluation, log=lambda _: None)
    stored = FairnessAudit.model_validate_json((evaluation / "fairness_audit.json").read_text(encoding="utf-8"))
    assert stored == audit and audit.caveat == REPORT_CAVEAT and audit.real_data_fairness == "AWAITING_DATA"
    assert (evaluation / "audit_groups.json").is_file() and (evaluation / "AUDIT_GROUPS_DATA_CARD.md").is_file()
    flagged = sum(probability[s] >= 0.25 + 0.01 * (i % 5) for i, s in enumerate(ids))
    gender = audit.scenarios[0].attributes[1]
    assert gender.attribute == "gender"
    assert sum(g.flagged_rate.numerator for g in gender.groups) == flagged
    assert sum(g.count for g in gender.groups) == N
    for scenario in audit.scenarios:
        for attribute in scenario.attributes:
            low, high = attribute.equalized_odds_bootstrap_95
            assert low <= high and attribute.bootstrap_replicates_used > 0
            for g in attribute.groups:
                assert g.tpr.wilson_95 is not None and g.fpr.wilson_95 is not None
    # Audit attributes never leak into the model-facing report.
    assert "gender" not in (evaluation / "report.json").read_text(encoding="utf-8")
