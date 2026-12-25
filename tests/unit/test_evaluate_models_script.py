"""End-to-end run of scripts/evaluate_models.py on a tiny, explicitly SYNTHETIC fixture.

The fixture is built directly as RiskDataset rows (no SMS pipeline) with fixture models trained by
the project's own train_all, so the script's gate, experiments and report contract are exercised fast.
"""
import json
from pathlib import Path
import numpy as np
import pytest
from agrogami.datasets import DatasetIdentity, RiskDataset
from agrogami.evaluation.contracts import EvaluationReport, OofPredictions
from agrogami.risk.bridge import MODEL_FEATURES, stratified_split
from agrogami.risk.models import TreeHyperparameters
from agrogami.synthetic.pipeline import DATA_FILES, train_all
from scripts import evaluate_models

N = 500
NULLS_30D = 7


def write_fixture(root: Path, *, seed: int, prefix: str) -> Path:
    rng = np.random.default_rng(seed)
    data_dir = root / prefix
    data_dir.mkdir(parents=True)
    stability, margin, discipline = rng.beta(6, 3, N), rng.normal(0.12, 0.09, N), rng.beta(8, 1.5, N)
    z = -2.2 + 1.2 * (0.66 - stability) / 0.15 + (0.12 - margin) / 0.09 + 0.9 * (0.84 - discipline) / 0.10
    latent = 1 / (1 + np.exp(-z))
    labels = (rng.random(N) < latent).astype(int)
    ids = [f"SYNTHETIC-FIXTURE-{prefix}-{i:04d}" for i in range(N)]
    windows = {}
    for window in (90, 60, 30):
        noise = 90 / window
        inflow = rng.lognormal(np.log(60000 * window / 30), 0.4, N)
        outflow = inflow * (1 - margin + rng.normal(0, 0.03 * noise, N))
        windows[window] = np.column_stack([
            inflow, outflow, inflow - outflow, (1 - stability) * 1.5 + rng.normal(0, 0.1 * noise, N),
            np.clip(discipline + rng.normal(0, 0.08 * noise, N), 0, 1), rng.poisson(2 * (1 - discipline) * 5, N),
            np.clip(0.5 + 0.4 * stability + rng.normal(0, 0.05, N), 0, 1)])
    identity = DatasetIdentity(dataset_id=f"SYNTHETIC-evaluation-fixture-{prefix}-n{N}",
                               target_definition="SYNTHETIC fixture default label", scope="synthetic",
                               limitations=("SYNTHETIC test fixture",))
    dataset = RiskDataset(identity=identity, sample_ids=tuple(ids), feature_names=MODEL_FEATURES,
                          values=tuple(tuple(float(v) for v in row) for row in windows[90]), labels=tuple(int(y) for y in labels))
    for name, part in zip(DATA_FILES, stratified_split(dataset, seed=seed)):
        (data_dir / DATA_FILES[name]).write_text(part.model_dump_json(), encoding="utf-8")
    with (data_dir / "population.jsonl").open("w", encoding="utf-8") as handle:
        for i, sid in enumerate(ids):
            features = {str(w): dict(zip(MODEL_FEATURES, map(float, windows[w][i]))) for w in windows}
            if i < NULLS_30D:
                features["30"]["payment_punctuality"] = None
            handle.write(json.dumps({"sample_id": sid, "label": int(labels[i]),
                                     "latent_default_probability": float(latent[i]), "features": features}) + "\n")
    (data_dir / "generation_manifest.json").write_text(json.dumps({"seed": seed, "bridge": {"window_days": 90}}),
                                                       encoding="utf-8")
    return data_dir


@pytest.fixture(scope="module")
def evaluated(tmp_path_factory):
    root = tmp_path_factory.mktemp("evaluation-fixture")
    data_dir = write_fixture(root, seed=11, prefix="A")
    other = write_fixture(root, seed=12, prefix="B")
    report = train_all(data_dir, root / "models", seed=11, hyperparameters=TreeHyperparameters(), lr_c=0.5)
    (data_dir / "metrics.json").write_text(json.dumps(report), encoding="utf-8")
    out = root / "out"
    code = evaluate_models.main(["--data", str(data_dir), "--models", str(root / "models"), "--out", str(out),
                                 "--seeds", "0", "1", "--dataset-b", str(other), "--dataset-c", str(root / "absent"),
                                 "--quiet"])
    return root, data_dir, out, code


def test_script_writes_valid_synthetic_report(evaluated):
    _, _, out, code = evaluated
    assert code == 0
    report = EvaluationReport.model_validate_json((out / "report.json").read_text(encoding="utf-8"))
    assert report.scope.value == "SYNTHETIC_DEMO" and report.seeds == (0, 1) and report.gate.passed
    assert max(report.consistency_checks.values()) < 1e-9
    names = [r.name for r in report.comparison.rows]
    assert names == ["logistic", "lightgbm", "xgboost", "flag_nobody", "generating_rule"]
    assert all(not r.best_in for r in report.comparison.rows if r.kind == "reference")
    assert report.comparison.rows[3].metrics["precision"].mean is None  # undefined, never 0
    for runs in report.seeds_experiment.models.values():
        assert [r.seed for r in runs.per_seed] == [0, 1]
        assert all(r.train_rows + r.calibration_rows + r.test_rows == N for r in runs.per_seed)
    assert {c.model for c in report.fit_curves.curves} == {"logistic", "lightgbm", "xgboost"}
    assert all(len(c.x) == 300 for c in report.fit_curves.curves if c.model != "logistic")
    window_30 = next(v for v in report.ablation["history_window"].variants if v.window_days == 30)
    assert window_30.dropped_rows == NULLS_30D and window_30.rows == N - NULLS_30D
    assert report.explainability.additivity_error_max < 1e-5
    assert {w.which for w in report.explainability.waterfalls} == {"highest_risk", "lowest_risk"}


def test_oof_predictions_cover_every_borrower_once(evaluated):
    _, _, out, _ = evaluated
    oof = OofPredictions.model_validate_json((out / "oof_predictions.json").read_text(encoding="utf-8"))
    for rows in oof.predictions.values():
        assert len(rows) == N and len({r.sample_id for r in rows}) == N
        assert {r.fold for r in rows} == {0, 1, 2, 3, 4}


def test_cross_dataset_matrix_skips_absent_dataset(evaluated):
    _, _, out, _ = evaluated
    cross = EvaluationReport.model_validate_json((out / "report.json").read_text(encoding="utf-8")).cross_dataset
    assert [d.name for d in cross.datasets] == ["A", "B"]
    cells = {(c.train, c.test): c for c in cross.cells}
    assert set(cells) == {("A", "A"), ("A", "B"), ("B", "A"), ("B", "B")}
    assert cells[("A", "B")].evaluated_on == "whole_dataset" and cells[("A", "B")].test_rows == N
    assert cells[("A", "A")].evaluated_on == "held_out_test_split" and not cells[("A", "A")].drop_vs_within
    assert set(cells[("A", "B")].drop_vs_within) == {"logistic", "lightgbm", "xgboost"}


def test_gate_failure_stops_before_writing(evaluated, tmp_path):
    root, data_dir, _, _ = evaluated
    metrics = json.loads((data_dir / "metrics.json").read_text(encoding="utf-8"))
    metrics["models"]["lightgbm"]["calibrated"]["auc"] = 0.1
    tampered = tmp_path / "tampered"
    tampered.mkdir()
    for path in data_dir.iterdir():
        (tampered / path.name).write_bytes(path.read_bytes())
    (tampered / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
    out = tmp_path / "out"
    assert evaluate_models.main(["--data", str(tampered), "--models", str(root / "models"), "--out", str(out),
                                 "--no-cross", "--quiet"]) == 2
    assert not (out / "report.json").exists()
