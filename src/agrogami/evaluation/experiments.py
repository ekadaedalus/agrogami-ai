"""Evaluation experiments over the SYNTHETIC population and the shipped demo models.

Shipped artefacts and data/synthetic are read only. Experiments fit their own models in memory:
through the lineage-validated pipeline (fit_calibrated, validate_evaluation) where it applies,
and through the same estimators with the same settings where a lineage validator does not fit
(feature subsets, other windows). A consistency check proves the two paths agree on the full model.
"""
import hashlib
import json
import platform
from math import ceil
from pathlib import Path
import numpy as np
from scipy.special import expit
from agrogami.calibration.core import Calibrator, logits, validate_evaluation
from agrogami.datasets import RiskDataset
from agrogami.evaluation import metrics as M
from agrogami.evaluation.contracts import (
    AblationBlock, AblationModel, AblationSeed, AblationVariant, BeeswarmPoint, Change, Comparison, ComparisonRow,
    ConfusionMatrix, CrossCell, CrossDataset, CrossDatasetInfo, CrossValidation, Diagnosis, EvaluationReport, Explainability, FitCurve, FitCurves, FoldRun, Gate,
    GateModel, GroupShare, LeadNote, OofPredictions, OofRow, Roc, RocCurve, SeedRun, SeedSeries, SeedsExperiment,
    Summary, ThresholdedResult, ThresholdMetrics, Waterfall, WaterfallStep)
from agrogami.risk.bridge import MODEL_FEATURES, MODEL_WINDOW, stratified_split, subset
from agrogami.risk.loading import load_risk_components
from agrogami.risk.models import LogisticRiskModel, TreeHyperparameters, ValidationScope
from agrogami.synthetic.pipeline import ALGORITHMS, REPORT_CAVEAT, fit_calibrated, load_splits

SEEDS = (0, 1, 2, 3, 4)
LR_C = 0.5
PRIMARY = "lightgbm"
CV_FOLDS = 5
CV_SEED = 0
TITLE = "Synthetic model evaluation"
POSITIVE_CLASS = "default (label 1); a borrower is flagged when probability >= threshold"
TABLE_METRICS = M.METRIC_NAMES
ABLATION_METRICS = ("roc_auc", "f1", "brier")
CALIBRATION_METRICS = ("roc_auc", "f1", "brier", "ece", "log_loss")
FEATURE_GROUPS = {
    "cash_flow_volume": ("external_inflow_total", "external_outflow_total", "net_external_cash_flow"),
    "inflow_variability": ("inflow_cv",),
    "payment_behaviour": ("payment_punctuality", "median_payment_delay_days"),
    "activity": ("active_day_share",),
}
TRAIT_GROUPS = {  # (features, generating-rule weight)
    "stability": (("inflow_cv", "active_day_share"), 1.2),
    "margin": (("external_inflow_total", "external_outflow_total", "net_external_cash_flow"), 1.0),
    "discipline": (("payment_punctuality", "median_payment_delay_days"), 0.9),
}
WINDOWS = (90, 60, 30)
OVERFIT_RELATIVE_RISE = 0.01
UNDERFIT_RELATIVE_FALL = 0.001
LOGISTIC_GAP = 0.05
LOGISTIC_TREE_MARGIN = 0.01
LEARNING_FRACTIONS = tuple(i / 10 for i in range(1, 11))

CONVENTIONS = {
    "positive_class": POSITIVE_CLASS,
    "operating_threshold": ("Per model and per run: the calibrated-probability threshold maximising Youden's J "
                            "(TPR - FPR) on that run's calibration split, never on test. Candidates are the distinct "
                            "calibration-split scores; ties go to the highest threshold."),
    "plus_minus": "'±' is the sample standard deviation (n-1) over seeds or folds",
    "undefined": "Undefined ratios (e.g. precision when nobody is flagged) are null, never 0",
    "f1": "F1 = 2TP / (2TP + FP + FN); 0 when TP = 0 and FN > 0",
    "ece": "Expected calibration error: count-weighted mean |mean probability - observed rate| over 10 equal-width bins",
    "log_loss": "Mean binary cross-entropy, probabilities clipped to [1e-15, 1-1e-15]",
    "splits": ("Seeded per-class shuffle 60/20/20 via agrogami.risk.bridge.stratified_split over all borrowers; "
               "borrower-disjoint by construction"),
    "seeds": "Seed s sets both the split and the tree random_state; logistic regression (lbfgs) is deterministic",
}


# ---------------------------------------------------------------- data helpers

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def full_dataset(splits: tuple[RiskDataset, ...]) -> RiskDataset:
    ids = [sid for d in splits for sid in d.sample_ids]
    values = [v for d in splits for v in d.values]
    labels = [y for d in splits for y in d.labels]
    if None in labels or len(set(ids)) != len(ids):
        raise ValueError("labelled, borrower-unique synthetic splits required")
    order = sorted(range(len(ids)), key=ids.__getitem__)
    return RiskDataset.model_validate(splits[0].model_dump() | {
        "sample_ids": tuple(ids[i] for i in order), "values": tuple(values[i] for i in order),
        "labels": tuple(labels[i] for i in order)})


def xy(data: RiskDataset, columns: tuple[str, ...] | None = None) -> tuple[np.ndarray, np.ndarray]:
    x = np.asarray(data.values, dtype=float)
    if columns is not None:
        x = x[:, [data.feature_names.index(c) for c in columns]]
    return x, np.asarray(data.labels, dtype=int)


def hyperparameters_for(seed: int) -> TreeHyperparameters:
    return TreeHyperparameters(**(TreeHyperparameters().model_dump() | {"random_state": seed}))


def raw_batch(model, x: np.ndarray) -> np.ndarray:
    """Vectorised equivalent of model.predict (checked against the per-row path in the gate)."""
    if isinstance(model, LogisticRiskModel):
        return expit(((x - np.asarray(model.mean)) / np.asarray(model.scale)) @ np.asarray(model.coefficients)
                     + model.intercept)
    return np.asarray(model.estimator.predict_proba(x), dtype=float)[:, 1]


def calibrate_batch(calibrator: Calibrator, p: np.ndarray) -> np.ndarray:
    a = calibrator.artifact
    if a.method == "sigmoid":
        return expit(a.coefficient * logits(np.asarray(p, dtype=float)) + a.intercept)
    return np.interp(p, a.x_thresholds, a.y_thresholds)


def stratified_two_way(ids: list[str], labels: list[int], first_fraction: float, seed: tuple[int, ...]
                       ) -> tuple[list[str], list[str]]:
    """Per-class seeded shuffle (same scheme as stratified_split) into two disjoint parts."""
    rng = np.random.default_rng(list(seed))
    first, second = [], []
    for label in (0, 1):
        members = sorted(sid for sid, y in zip(ids, labels) if y == label)
        order = [members[i] for i in rng.permutation(len(members))]
        cut = round(len(order) * first_fraction)
        first.extend(order[:cut])
        second.extend(order[cut:])
    return first, second


def thresholded(y_cal, p_cal, y_test, p_test) -> tuple[dict, dict]:
    threshold = M.youden_threshold(y_cal, p_cal)
    return threshold, M.classification_metrics(y_test, p_test, threshold["threshold"])


def summarise(rows: list[dict], names: tuple[str, ...]) -> dict[str, Summary]:
    return {name: Summary(**M.mean_sd([r[name] for r in rows])) for name in names}


def metrics_contract(m: dict) -> ThresholdMetrics:
    return ThresholdMetrics.model_validate(m)


# ---------------------------------------------------------------- shipped models / gate

def load_shipped(models_dir: Path) -> dict:
    shipped = {}
    for algorithm in ALGORITHMS:
        base = models_dir / algorithm
        model_path = base / ("model.json" if algorithm == "logistic" else "tree")
        background = base / "shap_background.json" if algorithm == PRIMARY else None
        model, calibrator, explainer = load_risk_components(model_path, base / "calibrator.json", background)
        if model.artifact.scope != ValidationScope.SYNTHETIC_DEMO:
            raise ValueError("shipped demo models must be SYNTHETIC_DEMO")
        shipped[algorithm] = {"model": model, "calibrator": calibrator, "explainer": explainer,
                              "background": json.loads(background.read_text(encoding="utf-8")) if background else None}
    return shipped


def shipped_predictions(shipped: dict, data: RiskDataset) -> dict[str, dict[str, np.ndarray]]:
    x, _ = xy(data)
    out = {}
    for algorithm, parts in shipped.items():
        raw = raw_batch(parts["model"], x)
        out[algorithm] = {"raw": raw, "calibrated": calibrate_batch(parts["calibrator"], raw)}
    return out


def run_gate(shipped: dict, test: RiskDataset, expected: dict) -> tuple[Gate, dict, float]:
    """Recompute calibrated AUC/Brier on the canonical test split through the per-row backend path."""
    _, y = xy(test)
    batch = shipped_predictions(shipped, test)
    models, max_path_gap = {}, 0.0
    for algorithm, parts in shipped.items():
        model, calibrator = parts["model"], parts["calibrator"]
        validate_evaluation(test, model.artifact, calibrator.artifact)
        per_row = np.asarray([calibrator.predict(model.predict(dict(zip(test.feature_names, row))))
                              for row in test.values])
        max_path_gap = max(max_path_gap, float(np.abs(per_row - batch[algorithm]["calibrated"]).max()))
        auc, brier = M.roc_auc(y, per_row), M.brier(y, per_row)
        want = expected["models"][algorithm]["calibrated"]
        models[algorithm] = GateModel(expected_auc=want["auc"], expected_brier=want["brier"], recomputed_auc=auc,
                                      recomputed_brier=brier,
                                      matches_at_4dp=round(auc, 4) == want["auc"] and round(brier, 4) == want["brier"])
    gate = Gate(passed=all(m.matches_at_4dp for m in models.values()) and max_path_gap < 1e-9,
                rule=("Calibrated ROC-AUC and Brier of each shipped model on the canonical test split, recomputed "
                      "through the backend's per-row predict path, must equal metrics.json at 4 decimal places; "
                      "the vectorised path used below must agree with the per-row path within 1e-9"),
                models=models)
    return gate, batch, max_path_gap


# ---------------------------------------------------------------- experiment 1/2: seeds and comparison

def fit_lineage(algorithm: str, train: RiskDataset, calibration: RiskDataset, test: RiskDataset, *,
                seed: int, method: str = "sigmoid", tag: str = "seed") -> dict:
    model, calibrator = fit_calibrated(algorithm, train, calibration, version=f"EVAL-{algorithm}-{tag}{seed}",
                                       hyperparameters=hyperparameters_for(seed), lr_c=LR_C, method=method)
    validate_evaluation(test, model.artifact, calibrator.artifact)
    x_cal, _ = xy(calibration)
    x_test, _ = xy(test)
    raw_cal, raw_test = raw_batch(model, x_cal), raw_batch(model, x_test)
    return {"model": model, "calibrator": calibrator, "raw_cal": raw_cal, "raw_test": raw_test,
            "cal": calibrate_batch(calibrator, raw_cal), "test": calibrate_batch(calibrator, raw_test)}


def seed_run(seed: int, train, calibration, test, threshold: dict | None, metrics: dict) -> SeedRun:
    return SeedRun(seed=seed, threshold=threshold["threshold"] if threshold else None,
                   youden_j=threshold["j"] if threshold else None, train_rows=len(train.sample_ids),
                   calibration_rows=len(calibration.sample_ids), test_rows=len(test.sample_ids),
                   test_defaults=sum(test.labels), metrics=metrics_contract(metrics))


def seeds_experiment(full: RiskDataset, latent: dict[str, float], seeds: tuple[int, ...], log) -> tuple[SeedsExperiment, dict]:
    runs: dict[str, list] = {a: [] for a in ALGORITHMS} | {"flag_nobody": [], "generating_rule": []}
    fitted: dict[tuple[str, int], dict] = {}
    for seed in seeds:
        train, calibration, test = stratified_split(full, seed=seed)
        _, y_cal = xy(calibration)
        _, y_test = xy(test)
        for algorithm in ALGORITHMS:
            fit = fit_lineage(algorithm, train, calibration, test, seed=seed)
            fit["splits"] = (train, calibration, test)
            fitted[(algorithm, seed)] = fit
            threshold, metrics = thresholded(y_cal, fit["cal"], y_test, fit["test"])
            runs[algorithm].append(seed_run(seed, train, calibration, test, threshold, metrics))
        rule_cal = np.asarray([latent[s] for s in calibration.sample_ids])
        rule_test = np.asarray([latent[s] for s in test.sample_ids])
        threshold, metrics = thresholded(y_cal, rule_cal, y_test, rule_test)
        runs["generating_rule"].append(seed_run(seed, train, calibration, test, threshold, metrics))
        nobody = M.classification_metrics(y_test, None, 0.0, flags=np.zeros(len(y_test), dtype=bool))
        runs["flag_nobody"].append(seed_run(seed, train, calibration, test, None, nobody))
        log(f"  seed {seed}: fitted {', '.join(ALGORITHMS)}")

    def series(name: str) -> SeedSeries:
        rows = [r.metrics.model_dump() for r in runs[name]]
        return SeedSeries(per_seed=tuple(runs[name]), summary=summarise(rows, TABLE_METRICS))

    experiment = SeedsExperiment(
        design=("For each seed, all borrowers are re-split 60/20/20 (stratified_split, seed = s) and each model is "
                "fitted on train with fit_calibrated (tree random_state = s, logistic C = 0.5), sigmoid-calibrated on "
                "the calibration split and scored on that seed's test split. 'flag_nobody' predicts no default for "
                "anyone (no score: AUC/Brier null). 'generating_rule' is the synthetic latent_default_probability "
                "(including the unobserved drivers), thresholded the same way; neither reference is a model."),
        models={a: series(a) for a in ALGORITHMS},
        references={"flag_nobody": series("flag_nobody"), "generating_rule": series("generating_rule")})
    return experiment, fitted


def comparison(experiment: SeedsExperiment) -> Comparison:
    rows, leads = [], []
    best_in: dict[str, list[str]] = {a: [] for a in ALGORITHMS}
    for metric in TABLE_METRICS:
        lower = metric in M.LOWER_IS_BETTER
        ranked = sorted(ALGORITHMS, key=lambda a: experiment.models[a].summary[metric].mean * (1 if lower else -1))
        best, runner = ranked[0], ranked[1]
        top = experiment.models[best].summary[metric].mean
        for a in ALGORITHMS:
            if experiment.models[a].summary[metric].mean == top:
                best_in[a].append(metric)
        b, r = experiment.models[best].summary[metric], experiment.models[runner].summary[metric]
        lead = abs(b.mean - r.mean)
        diffs = [x.metrics.model_dump()[metric] - y.metrics.model_dump()[metric]
                 for x, y in zip(experiment.models[best].per_seed, experiment.models[runner].per_seed)]
        leads.append(LeadNote(metric=metric, best=best, runner_up=runner, lead=lead, best_sd=b.sd, runner_up_sd=r.sd,
                              paired_difference_sd=float(np.std(diffs, ddof=1)),
                              lead_smaller_than_one_sd=lead < max(b.sd, r.sd)))
    for a in ALGORITHMS:
        rows.append(ComparisonRow(name=a, kind="model", metrics=experiment.models[a].summary, best_in=tuple(best_in[a])))
    for name, series in experiment.references.items():
        rows.append(ComparisonRow(name=name, kind="reference", metrics=series.summary))
    return Comparison(columns=TABLE_METRICS, lower_is_better=tuple(m for m in TABLE_METRICS if m in M.LOWER_IS_BETTER),
                      rows=tuple(rows), leads=tuple(leads),
                      best_rule="Best = highest mean over seeds (lowest for error_rate and brier) among the three models only",
                      lead_rule=("lead = |best mean - runner-up mean|; flagged when lead < max(best sd, runner-up sd). "
                                 "paired_difference_sd (SD of per-seed best - runner-up) is recorded for context"))


# ---------------------------------------------------------------- experiment 3: cross-validation

def cross_validation(full: RiskDataset, out_dir: Path, dataset_id: str, log) -> CrossValidation:
    from sklearn.model_selection import StratifiedKFold
    x, y = xy(full)
    ids = list(full.sample_ids)
    folds: dict[str, list[FoldRun]] = {a: [] for a in ALGORITHMS}
    oof: dict[str, list[OofRow]] = {a: [] for a in ALGORITHMS}
    splitter = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=CV_SEED)
    for fold, (rest_index, test_index) in enumerate(splitter.split(x, y)):
        rest_ids = [ids[i] for i in rest_index]
        train_ids, cal_ids = stratified_two_way(rest_ids, [int(y[i]) for i in rest_index], 0.75, (CV_SEED, fold))
        train, calibration = subset(full, train_ids), subset(full, cal_ids)
        test = subset(full, [ids[i] for i in test_index])
        _, y_cal = xy(calibration)
        _, y_test = xy(test)
        for algorithm in ALGORITHMS:
            fit = fit_lineage(algorithm, train, calibration, test, seed=CV_SEED, tag=f"cv{fold}-seed")
            threshold, metrics = thresholded(y_cal, fit["cal"], y_test, fit["test"])
            folds[algorithm].append(FoldRun(fold=fold, train_rows=len(train_ids), calibration_rows=len(cal_ids),
                                            test_rows=len(test.sample_ids), test_defaults=int(y_test.sum()),
                                            threshold=threshold["threshold"], youden_j=threshold["j"],
                                            metrics=metrics_contract(metrics)))
            oof[algorithm].extend(OofRow(sample_id=s, label=int(l), probability=float(p), fold=fold)
                                  for s, l, p in zip(test.sample_ids, y_test, fit["test"]))
        log(f"  fold {fold}: fitted {', '.join(ALGORITHMS)}")
    design = (f"StratifiedKFold(n_splits={CV_FOLDS}, shuffle=True, random_state={CV_SEED}) over all borrowers sorted by "
              f"sample_id. In each fold the other rows are split 75/25 into train/calibration by a per-class seeded "
              f"shuffle (seed ({CV_SEED}, fold)); models via fit_calibrated with tree random_state {CV_SEED}, sigmoid "
              "calibration; thresholds by Youden's J on the fold's calibration split.")
    predictions = OofPredictions(scope=ValidationScope.SYNTHETIC_DEMO, dataset_id=dataset_id, caveat=REPORT_CAVEAT,
                                 design=design, predictions={a: tuple(sorted(r, key=lambda o: o.sample_id))
                                                             for a, r in oof.items()})
    out_dir.mkdir(parents=True, exist_ok=True)
    oof_path = out_dir / "oof_predictions.json"
    oof_path.write_text(predictions.model_dump_json(indent=1) + "\n", encoding="utf-8")
    return CrossValidation(design=design, folds={a: tuple(r) for a, r in folds.items()},
                           summary={a: summarise([f.metrics.model_dump() for f in r], TABLE_METRICS)
                                    for a, r in folds.items()},
                           oof_predictions_file=oof_path.name, oof_predictions_sha256=sha256(oof_path))


# ---------------------------------------------------------------- experiments 4/5: canonical test split

def confusion_matrix(comp: Comparison, shipped_cal: dict, shipped_test: dict, y_cal, y_test) -> ConfusionMatrix:
    auc = {r.name: r.metrics["roc_auc"].mean for r in comp.rows if r.kind == "model"}
    top = max(auc.values())
    chosen = PRIMARY if auc[PRIMARY] == top else max(auc, key=auc.get)
    threshold, metrics = thresholded(y_cal, shipped_cal[chosen]["calibrated"], y_test, shipped_test[chosen]["calibrated"])
    at_half = M.classification_metrics(y_test, shipped_test[PRIMARY]["calibrated"], 0.5)
    return ConfusionMatrix(
        model=chosen, selection_rule="Shipped model with the best mean ROC-AUC across seeds (comparison table); ties go to LightGBM, the pre-declared primary",
        split="canonical test", threshold=threshold["threshold"],
        threshold_source="Youden's J on the canonical calibration split using the shipped model and calibrator",
        youden_j=threshold["j"], metrics=metrics_contract(metrics), footnote_model=PRIMARY,
        footnote_at_0_5=ThresholdedResult(threshold=0.5, metrics=metrics_contract(at_half)),
        footnote=(f"At a 0.5 threshold the primary model flags {at_half['confusion']['tp'] + at_half['confusion']['fp']} "
                  f"of {len(y_test)} test borrowers: calibrated default probabilities in this population rarely reach 0.5."))


def roc(shipped_test: dict, rule_test: np.ndarray, y_test: np.ndarray) -> Roc:
    curves = []
    for algorithm in ALGORITHMS:
        pts = M.roc_points(y_test, shipped_test[algorithm]["calibrated"])
        curves.append(RocCurve(name=algorithm, kind="shipped_model", **pts))
    curves.append(RocCurve(name="generating_rule", kind="reference", **M.roc_points(y_test, rule_test)))
    return Roc(split="canonical test", rows=len(y_test), defaults=int(y_test.sum()), curves=tuple(curves),
               note=("Points from sklearn roc_curve on calibrated probabilities (drop_intermediate=True); the first "
                     "threshold is null (+inf). The generating rule uses unobserved drivers and is a reference, not a "
                     "model. The chance diagonal is added by the app."))


# ---------------------------------------------------------------- experiment 6: fit curves

FIT_RULES = {
    "boosting": (f"Over rounds k = 1..N on raw (uncalibrated) probabilities. k* = argmin of validation log loss. "
                 f"OVERFITTING if validation loss at N exceeds its minimum by more than {OVERFIT_RELATIVE_RISE:.0%} "
                 f"(relative), k* < N, and training loss at N is below training loss at k*. Otherwise UNDERFITTING if "
                 f"validation loss at N is lower than at round ceil(0.9N) by more than {UNDERFIT_RELATIVE_FALL:.1%} "
                 f"(relative), i.e. still falling over the last 10% of rounds. Otherwise WELL_FITTED."),
    "logistic": (f"Learning curve over nested stratified training subsets (10%..100% of the canonical train split, "
                 f"seed 0), refitted with the shipped settings (C = {LR_C}). OVERFITTING if validation log loss at full "
                 f"size exceeds training log loss by more than {LOGISTIC_GAP:.0%} of training loss. Otherwise "
                 f"UNDERFITTING if full-size validation loss exceeds the best shipped tree model's final-round "
                 f"validation loss by more than {LOGISTIC_TREE_MARGIN:.0%} (relative): the curves have converged but a "
                 f"more flexible model on the same data does better. Otherwise WELL_FITTED."),
}


def boosting_curve(algorithm: str, model, x_train, y_train, x_val, y_val) -> FitCurve:
    if algorithm == "lightgbm":
        booster = model.shap_estimator
        rounds = booster.num_trees()
        predict = lambda x, k: booster.predict(x, num_iteration=k)
    else:
        rounds = model.estimator.get_booster().num_boosted_rounds()
        predict = lambda x, k: model.estimator.predict_proba(x, iteration_range=(0, k))[:, 1]
    ks = list(range(1, rounds + 1))
    train = [M.log_loss(y_train, predict(x_train, k)) for k in ks]
    val = [M.log_loss(y_val, predict(x_val, k)) for k in ks]
    n = len(ks)
    best = int(np.argmin(val))
    k90 = ceil(0.9 * n)
    rise = (val[-1] - val[best]) / val[best]
    fall = (val[k90 - 1] - val[-1]) / val[k90 - 1]
    train_still_falling = train[-1] < train[best]
    if rise > OVERFIT_RELATIVE_RISE and best < n - 1 and train_still_falling:
        code = "OVERFITTING"
    elif fall > UNDERFIT_RELATIVE_FALL:
        code = "UNDERFITTING"
    else:
        code = "WELL_FITTED"
    numbers = {"rounds": n, "best_round": best + 1, "validation_min": val[best], "validation_final": val[-1],
               "relative_rise_above_min": rise, "round_at_90pct": k90, "validation_at_90pct": val[k90 - 1],
               "relative_fall_over_last_10pct": fall, "train_final": train[-1], "train_at_best_round": train[best],
               "train_still_falling_after_best": train_still_falling, "final_gap": val[-1] - train[-1]}
    return FitCurve(model=algorithm, x_label="boosting round", x=tuple(ks), train_log_loss=tuple(train),
                    validation_log_loss=tuple(val), diagnosis=Diagnosis(code=code, numbers=numbers))


def logistic_curve(train: RiskDataset, x_val, y_val, best_tree_val: float) -> FitCurve:
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    rng = np.random.default_rng(0)
    by_class = {}
    for label in (0, 1):
        members = sorted(i for i, y in enumerate(train.labels) if y == label)
        by_class[label] = [members[i] for i in rng.permutation(len(members))]
    x_all, y_all = xy(train)
    sizes, train_loss, val_loss = [], [], []
    for fraction in LEARNING_FRACTIONS:
        index = sorted(i for label in (0, 1) for i in by_class[label][:round(len(by_class[label]) * fraction)])
        x, y = x_all[index], y_all[index]
        scaler = StandardScaler().fit(x)
        fitted = LogisticRegression(C=LR_C, solver="lbfgs", max_iter=2000, random_state=0).fit(scaler.transform(x), y)
        prob = lambda z: expit(scaler.transform(z) @ fitted.coef_[0] + fitted.intercept_[0])
        sizes.append(len(index))
        train_loss.append(M.log_loss(y, prob(x)))
        val_loss.append(M.log_loss(y_val, prob(x_val)))
    gap = (val_loss[-1] - train_loss[-1]) / train_loss[-1]
    vs_tree = (val_loss[-1] - best_tree_val) / best_tree_val
    if gap > LOGISTIC_GAP:
        code = "OVERFITTING"
    elif vs_tree > LOGISTIC_TREE_MARGIN:
        code = "UNDERFITTING"
    else:
        code = "WELL_FITTED"
    numbers = {"train_final": train_loss[-1], "validation_final": val_loss[-1], "relative_gap": gap,
               "best_tree_validation_final": best_tree_val, "relative_excess_over_best_tree": vs_tree,
               "validation_change_over_last_10pct_of_sizes": val_loss[-1] - val_loss[-2]}
    return FitCurve(model="logistic", x_label="training rows", x=tuple(sizes), train_log_loss=tuple(train_loss),
                    validation_log_loss=tuple(val_loss), diagnosis=Diagnosis(code=code, numbers=numbers))


def fit_curves(shipped: dict, train: RiskDataset, calibration: RiskDataset) -> FitCurves:
    x_train, y_train = xy(train)
    x_val, y_val = xy(calibration)
    curves = [boosting_curve(a, shipped[a]["model"], x_train, y_train, x_val, y_val) for a in ("lightgbm", "xgboost")]
    best_tree = min(c.validation_log_loss[-1] for c in curves)
    curves.insert(0, logistic_curve(train, x_val, y_val, best_tree))
    return FitCurves(training_split="canonical train", validation_split="canonical calibration (never used to fit the models)",
                     probability_stage="raw model probability (the calibrator was fitted to the final ensemble only)",
                     rules=FIT_RULES, curves=tuple(curves))


# ---------------------------------------------------------------- experiment 7: ablation

def fit_direct(algorithm: str, x_train, y_train, x_cal, y_cal, seed: int):
    """Same estimators and settings as LogisticRiskModel.fit / TreeRiskModel.fit / sigmoid Calibrator.fit."""
    from sklearn.linear_model import LogisticRegression
    if algorithm == "logistic":
        from sklearn.preprocessing import StandardScaler
        scaler = StandardScaler().fit(x_train)
        lr = LogisticRegression(C=LR_C, solver="lbfgs", max_iter=2000, random_state=0).fit(scaler.transform(x_train), y_train)
        mean, scale, coef, intercept = scaler.mean_, scaler.scale_, lr.coef_[0], float(lr.intercept_[0])
        raw = lambda x: expit(((x - mean) / scale) @ coef + intercept)
    else:
        params = hyperparameters_for(seed).estimator_params(algorithm)
        if algorithm == "lightgbm":
            from lightgbm import LGBMClassifier
            estimator = LGBMClassifier(**params)
        else:
            from xgboost import XGBClassifier
            estimator = XGBClassifier(**params, eval_metric="logloss", tree_method="hist", enable_categorical=False)
        estimator.fit(x_train, y_train)
        raw = lambda x: np.asarray(estimator.predict_proba(x), dtype=float)[:, 1]
    raw_cal = raw(x_cal)
    sigmoid = LogisticRegression(C=1e6, max_iter=2000).fit(logits(raw_cal).reshape(-1, 1), y_cal)
    a, b = float(sigmoid.coef_[0][0]), float(sigmoid.intercept_[0])
    return lambda x: expit(a * logits(raw(x)) + b), raw_cal


def score_variant(y_cal, p_cal, y_test, p_test, names: tuple[str, ...]) -> tuple[float, dict]:
    threshold, metrics = thresholded(y_cal, p_cal, y_test, p_test)
    values = {"roc_auc": metrics["roc_auc"], "f1": metrics["f1"], "brier": metrics["brier"],
              "ece": M.expected_calibration_error(y_test, p_test), "log_loss": M.log_loss(y_test, p_test)}
    return threshold["threshold"], {n: values[n] for n in names}


def ablation_model(per_seed: list[AblationSeed], full: list[AblationSeed] | None, names) -> AblationModel:
    rows = [s.metrics for s in per_seed]
    change = {}
    for n in names:
        if full is None:
            change[n] = Change(mean_change=0.0, paired_sd=0.0)
            continue
        diffs = [a.metrics[n] - b.metrics[n] for a, b in zip(per_seed, full)]
        change[n] = Change(mean_change=float(np.mean(diffs)), paired_sd=float(np.std(diffs, ddof=1)) if len(diffs) > 1 else None)
    return AblationModel(per_seed=tuple(per_seed), summary=summarise(rows, names), change_vs_full=change)


def feature_ablation(full: RiskDataset, seeds, log) -> tuple[AblationBlock, dict]:
    groups = FEATURE_GROUPS
    variants = {"full": ("All seven model features", MODEL_FEATURES)}
    for group, features in groups.items():
        variants[f"without_{group}"] = (f"Remove {group.replace('_', ' ')} ({', '.join(features)})",
                                        tuple(f for f in MODEL_FEATURES if f not in features))
    dropped = groups["inflow_variability"] + groups["activity"]
    variants["without_variability_and_activity"] = (f"Remove inflow variability and activity ({', '.join(dropped)})",
                                                    tuple(f for f in MODEL_FEATURES if f not in dropped))
    runs = {(v, a): [] for v in variants for a in ALGORITHMS}
    for seed in seeds:
        train, calibration, test = stratified_split(full, seed=seed)
        for name, (_, features) in variants.items():
            x_tr, y_tr = xy(train, features)
            x_cal, y_cal = xy(calibration, features)
            x_te, y_te = xy(test, features)
            for algorithm in ALGORITHMS:
                predict, _ = fit_direct(algorithm, x_tr, y_tr, x_cal, y_cal, seed)
                threshold, values = score_variant(y_cal, predict(x_cal), y_te, predict(x_te), ABLATION_METRICS)
                runs[(name, algorithm)].append(AblationSeed(seed=seed, threshold=threshold, metrics=values))
        log(f"  seed {seed}: {len(variants)} feature variants")
    block = AblationBlock(
        description=("Remove one feature group at a time (and variability + activity together). Same seeds and splits "
                     "as the seed experiment; estimators built directly with the same settings (a feature subset does "
                     "not match the shipped lineage schema)."),
        metrics=ABLATION_METRICS, reference_variant="full",
        variants=tuple(AblationVariant(name=name, description=desc, features=features, window_days=MODEL_WINDOW,
                                       calibration="sigmoid", rows=len(full.sample_ids),
                                       models={a: ablation_model(runs[(name, a)], None if name == "full" else runs[("full", a)],
                                                                 ABLATION_METRICS) for a in ALGORITHMS})
                       for name, (desc, features) in variants.items()))
    return block, runs


def window_dataset(full: RiskDataset, population: dict[str, dict], window: int) -> tuple[RiskDataset, dict[str, int]]:
    ids, values, labels, dropped = [], [], [], {}
    for sid in full.sample_ids:
        record = population[sid]
        row = record["features"][str(window)]
        missing = [f for f in MODEL_FEATURES if row.get(f) is None]
        if missing:
            dropped[missing[0]] = dropped.get(missing[0], 0) + 1
            continue
        ids.append(sid)
        values.append(tuple(float(row[f]) for f in MODEL_FEATURES))
        labels.append(int(record["label"]))
    identity = full.identity.model_copy(update={"dataset_id": f"{full.identity.dataset_id}:window{window}d-complete-rows"})
    data = RiskDataset(identity=identity, sample_ids=tuple(ids), feature_names=MODEL_FEATURES, values=tuple(values),
                       labels=tuple(labels))
    return data, dropped


def window_ablation(full: RiskDataset, population: dict[str, dict], seeds, full_runs: dict, log) -> tuple[AblationBlock, float]:
    variants, consistency = [], 0.0
    for window in WINDOWS:
        data, dropped = window_dataset(full, population, window)
        if window == MODEL_WINDOW:
            if data.sample_ids != full.sample_ids or any(d.labels != f.labels for d, f in [(data, full)]):
                raise ValueError("population.jsonl 90-day rows disagree with the canonical splits")
            consistency = float(np.abs(np.asarray(data.values) - np.asarray(full.values)).max())
        runs = {a: [] for a in ALGORITHMS}
        for seed in seeds:
            if window == MODEL_WINDOW and consistency == 0.0:
                for a in ALGORITHMS:
                    runs[a] = list(full_runs[("full", a)])
                break
            train, calibration, test = stratified_split(data, seed=seed)
            x_tr, y_tr = xy(train)
            x_cal, y_cal = xy(calibration)
            x_te, y_te = xy(test)
            for algorithm in ALGORITHMS:
                predict, _ = fit_direct(algorithm, x_tr, y_tr, x_cal, y_cal, seed)
                threshold, values = score_variant(y_cal, predict(x_cal), y_te, predict(x_te), ABLATION_METRICS)
                runs[algorithm].append(AblationSeed(seed=seed, threshold=threshold, metrics=values))
        variants.append((window, data, dropped, runs))
        log(f"  window {window}d: {len(data.sample_ids)} complete rows, {sum(dropped.values())} dropped")
    reference = variants[0][3]
    block = AblationBlock(
        description=("History window: per-window feature values from population.jsonl. Borrowers with a null in any of "
                     "the seven features are dropped (never zero-filled) and counted by the first null feature; each "
                     "window is re-split with the same seeds over its complete rows."),
        metrics=ABLATION_METRICS, reference_variant=f"window_{MODEL_WINDOW}d",
        variants=tuple(AblationVariant(name=f"window_{w}d", description=f"{w}-day feature window" + (" (current)" if w == MODEL_WINDOW else ""),
                                       features=MODEL_FEATURES, window_days=w, calibration="sigmoid",
                                       rows=len(d.sample_ids), dropped_rows=sum(dr.values()), dropped_by_feature=dr,
                                       models={a: ablation_model(r[a], None if w == MODEL_WINDOW else reference[a], ABLATION_METRICS)
                                               for a in ALGORITHMS})
                       for w, d, dr, r in variants),
        note=("population.jsonl keeps values only, not feature reason flags, so rows are filtered on nulls; the 90-day "
              "values are checked to equal the canonical split values. When a window drops rows its splits differ, so "
              "change_vs_full pairs seeds, not borrowers."))
    return block, consistency


def calibration_ablation(fitted: dict, seeds) -> AblationBlock:
    runs = {(m, a): [] for m in ("none", "sigmoid", "isotonic") for a in ALGORITHMS}
    for seed in seeds:
        for algorithm in ALGORITHMS:
            fit = fitted[(algorithm, seed)]
            train, calibration, test = fit["splits"]
            _, y_cal = xy(calibration)
            _, y_te = xy(test)
            isotonic = Calibrator.fit(fit["raw_cal"].tolist(), list(y_cal), list(calibration.sample_ids),
                                      model=fit["model"].artifact, dataset_id=calibration.identity.dataset_id,
                                      version=f"EVAL-{algorithm}-seed{seed}-isotonic", method="isotonic", data=calibration)
            validate_evaluation(test, fit["model"].artifact, isotonic.artifact)
            options = {"none": (fit["raw_cal"], fit["raw_test"]), "sigmoid": (fit["cal"], fit["test"]),
                       "isotonic": (calibrate_batch(isotonic, fit["raw_cal"]), calibrate_batch(isotonic, fit["raw_test"]))}
            for method, (p_cal, p_te) in options.items():
                threshold, values = score_variant(y_cal, p_cal, y_te, p_te, CALIBRATION_METRICS)
                runs[(method, algorithm)].append(AblationSeed(seed=seed, threshold=threshold, metrics=values))
    descriptions = {"none": "Raw model probability, no calibration step", "sigmoid": "Sigmoid (Platt) on the calibration split (current)",
                    "isotonic": "Isotonic regression on the calibration split (Calibrator, method='isotonic')"}
    return AblationBlock(
        description="Calibration step on the same fitted models and splits as the seed experiment.",
        metrics=CALIBRATION_METRICS, reference_variant="sigmoid",
        variants=tuple(AblationVariant(name=m, description=descriptions[m], features=MODEL_FEATURES, window_days=MODEL_WINDOW,
                                       calibration=m, rows=len(fitted[(ALGORITHMS[0], seeds[0])]["splits"][0].sample_ids) * 5 // 3,
                                       models={a: ablation_model(runs[(m, a)], None if m == "sigmoid" else runs[("sigmoid", a)],
                                                                 CALIBRATION_METRICS) for a in ALGORITHMS})
                       for m in ("none", "sigmoid", "isotonic")),
        note="Thresholds are re-chosen by Youden's J on each variant's own calibration-split probabilities.")


# ---------------------------------------------------------------- experiment 8: explainability

def explainability(shipped: dict, test: RiskDataset, calibrated_test: np.ndarray) -> Explainability:
    parts = shipped[PRIMARY]
    provider, background = parts["explainer"], parts["background"]
    names = test.feature_names
    import logging
    masker_log = logging.getLogger("shap")  # shap.maskers._tabular logs here
    level = masker_log.level
    masker_log.setLevel(logging.ERROR)  # the per-call subsampling warning is recorded in the report instead
    try:
        explanations = [provider(dict(zip(names, row))) for row in test.values]
    finally:
        masker_log.setLevel(level)
    shap = np.asarray([[e.contributions[n] for n in names] for e in explanations])
    mean_abs = {n: float(v) for n, v in zip(names, np.abs(shap).mean(axis=0))}
    total = sum(mean_abs.values())
    share = {n: v / total for n, v in mean_abs.items()}
    from scipy.stats import rankdata
    matrix = np.asarray(test.values, dtype=float)
    percentile = (rankdata(matrix, axis=0) - 1) / max(1, len(matrix) - 1)
    beeswarm = {n: tuple(BeeswarmPoint(sample_id=s, feature_value=float(matrix[i, j]),
                                       feature_value_percentile=float(percentile[i, j]), shap_value=float(shap[i, j]))
                         for i, s in enumerate(test.sample_ids))
                for j, n in enumerate(names)}
    order = sorted(range(len(test.sample_ids)), key=lambda i: (calibrated_test[i], explanations[i].target_value, test.sample_ids[i]))

    def waterfall(which: str, i: int) -> Waterfall:
        e = explanations[i]
        ordered = sorted(((n, float(test.values[i][j]), e.contributions[n]) for j, n in enumerate(names)),
                         key=lambda item: -abs(item[2]))
        steps, position = [], e.base_value
        for n, value, contribution in ordered:
            steps.append(WaterfallStep(feature=n, feature_value=value, shap_value=contribution, start=position,
                                       end=position + contribution))
            position += contribution
        return Waterfall(which=which, sample_id=test.sample_ids[i], label=int(test.labels[i]),
                         calibrated_probability=float(calibrated_test[i]), base_value=e.base_value, steps=tuple(steps),
                         target_value=e.target_value, additivity_error=e.additivity_error)

    logistic = shipped["logistic"]["model"]
    coefficients = dict(zip(logistic.artifact.feature_names, logistic.coefficients))
    coef_total = sum(abs(c) for c in coefficients.values())
    weight_total = sum(w for _, w in TRAIT_GROUPS.values())
    groups = tuple(GroupShare(group=g, features=features, shap_share=sum(share[f] for f in features),
                              logistic_abs_coefficient_share=sum(abs(coefficients[f]) for f in features) / coef_total,
                              rule_weight=w, rule_weight_share=w / weight_total)
                   for g, (features, w) in TRAIT_GROUPS.items())
    errors = [e.additivity_error for e in explanations]
    return Explainability(
        model=PRIMARY, split="canonical test", rows=len(explanations),
        explainer={"function": "agrogami.explainability.core.explain_tree via agrogami.risk.loading.load_risk_components",
                   "algorithm": "shap.TreeExplainer", "model_output": "raw", "feature_perturbation": "interventional",
                   "check_additivity": "true",
                   "background_rows_supplied": str(len(background["rows"])),
                   "background_rows_used": str(min(100, len(background["rows"]))),
                   "background_note": ("shap's tabular masker keeps at most max_samples=100 background rows (its "
                                       "default), so the app's explainer subsamples the supplied background")},
        background_identity=background["identity"], target=explanations[0].target,
        mean_abs_shap=mean_abs, mean_abs_shap_share=share, beeswarm=beeswarm,
        waterfalls=(waterfall("highest_risk", order[-1]), waterfall("lowest_risk", order[0])),
        additivity_error_max=max(errors), additivity_error_mean=float(np.mean(errors)),
        logistic_standardised_coefficients=coefficients, group_shares=groups,
        note=("SHAP values are associational attributions on the raw log-odds margin, not causal effects and not "
              "calibrated-probability contributions. Logistic coefficients are per one training-split SD of each "
              "feature; positive means higher default risk. Rule weights act on standardised latent traits (plus "
              "unobserved drivers), while SHAP shares act on noisy observed features, so the two need not agree. "
              "Highest/lowest risk is by calibrated probability (ties: raw margin, then sample_id)."))


# ---------------------------------------------------------------- cross-dataset generalisation

CROSS_METRICS = ("roc_auc", "f1", "recall", "brier", "mean_predicted_default_rate", "observed_default_rate")
CROSS_CAVEAT = ("All three datasets come from the same generator and label rule, so this shows the models did not "
                "memorise one sample and how they behave under a population shift; it is not evidence of transfer to "
                "real borrowers.")


def load_population(data_dir: Path) -> dict[str, dict]:
    rows = [json.loads(line) for line in (data_dir / "population.jsonl").read_text(encoding="utf-8").splitlines() if line]
    return {r["sample_id"]: r for r in rows}


def cross_scores(y_test, p_test, threshold: float) -> dict:
    m = M.classification_metrics(y_test, p_test, threshold)
    return {"roc_auc": m["roc_auc"], "f1": m["f1"], "recall": m["recall"], "brier": m["brier"],
            "mean_predicted_default_rate": float(np.mean(p_test)), "observed_default_rate": float(np.mean(y_test))}


def cross_dataset(sources: dict[str, Path], seeds: tuple[int, ...], reuse: dict[str, dict], log) -> CrossDataset:
    """Train on each source (60/20/20 per seed), test on its held-out split and on the whole of every other dataset.

    Other datasets carry different dataset ids, so the lineage validator (correctly) refuses them; they are
    scored here with the same vectorised predict + calibrator path, after an explicit borrower-overlap check.
    """
    data, latent, infos = {}, {}, []
    for name, directory in sources.items():
        full = full_dataset(load_splits(directory))
        manifest = json.loads((directory / "generation_manifest.json").read_text(encoding="utf-8"))
        population = load_population(directory)
        data[name] = full
        latent[name] = {sid: float(population[sid]["latent_default_probability"]) for sid in full.sample_ids}
        y = np.asarray(full.labels, dtype=int)
        infos.append(CrossDatasetInfo(name=name, dataset_id=full.identity.dataset_id,
                                      profile=manifest.get("profile", {}).get("name", "default"),
                                      generator_seed=manifest["seed"], rows=len(y), default_rate=float(y.mean()),
                                      generating_rule_auc=M.roc_auc(y, [latent[name][s] for s in full.sample_ids])))
    ids = {name: set(d.sample_ids) for name, d in data.items()}
    for a in data:
        for b in data:
            if a != b and ids[a] & ids[b]:
                raise ValueError(f"borrower overlap between datasets {a} and {b}")
    cells: dict[tuple[str, str], dict] = {}
    for source, full in data.items():
        for seed in seeds:
            train, calibration, test = stratified_split(full, seed=seed)
            seen = set(train.sample_ids) | set(calibration.sample_ids)
            _, y_cal = xy(calibration)
            for algorithm in ALGORITHMS:
                fit = reuse.get(source, {}).get((algorithm, seed)) or fit_lineage(
                    algorithm, train, calibration, test, seed=seed, tag=f"{source}-seed")
                threshold = M.youden_threshold(y_cal, fit["cal"])["threshold"]
                for target, other in data.items():
                    evaluated = test if target == source else other
                    if seen & set(evaluated.sample_ids):
                        raise ValueError("train/calibration and test borrowers overlap")
                    x_t, y_t = xy(evaluated)
                    probabilities = calibrate_batch(fit["calibrator"], raw_batch(fit["model"], x_t))
                    cell = cells.setdefault((source, target), {"rows": len(y_t), "models": {}, "rule": []})
                    cell["models"].setdefault(algorithm, []).append(cross_scores(y_t, probabilities, threshold))
                    if algorithm == ALGORITHMS[0]:
                        cell["rule"].append(M.roc_auc(y_t, [latent[target][s] for s in evaluated.sample_ids]))
        log(f"  source {source}: {len(seeds)} seeds x {len(ALGORITHMS)} models scored on {len(data)} datasets")
    out = []
    for (source, target), cell in cells.items():
        within = cells[(source, source)]["models"]
        drop = {} if source == target else {
            a: {m: Change(mean_change=float(np.mean(d := [x[m] - w[m] for x, w in zip(runs, within[a])])),
                          paired_sd=float(np.std(d, ddof=1)))
                for m in CROSS_METRICS if m != "observed_default_rate"}
            for a, runs in cell["models"].items()}
        out.append(CrossCell(train=source, test=target,
                             evaluated_on="held_out_test_split" if source == target else "whole_dataset",
                             test_rows=cell["rows"], models={a: summarise(r, CROSS_METRICS) for a, r in cell["models"].items()},
                             drop_vs_within=drop, generating_rule_auc=Summary(**M.mean_sd(cell["rule"]))))
    return CrossDataset(
        design=("For each source dataset and seed, the source is split 60/20/20 (stratified_split), the three models are "
                "fitted and sigmoid-calibrated with the current hyperparameters (fit_calibrated, tree random_state = "
                "seed), and the operating threshold is chosen by Youden's J on the source calibration split only. "
                "Each model is tested on the source's held-out test split (diagonal) and on the whole of every other "
                "dataset. The generating rule's AUC on the same evaluated rows is the ceiling."),
        caveat=CROSS_CAVEAT, metrics=CROSS_METRICS, datasets=tuple(infos), cells=tuple(out),
        overlap_check=("Asserted: no borrower appears in two datasets, and no train/calibration borrower is in any "
                       "evaluated test set"))


# ---------------------------------------------------------------- orchestration

def input_fingerprints(data_dir: Path, models_dir: Path) -> dict[str, str]:
    files = {f"data/{p.name}": p for p in sorted(data_dir.iterdir()) if p.is_file()
             and p.name in {"risk_train.json", "risk_calibration.json", "risk_test.json", "population.jsonl",
                            "metrics.json", "generation_manifest.json"}}
    files |= {f"models/{p.relative_to(models_dir).as_posix()}": p for p in sorted(models_dir.rglob("*")) if p.is_file()}
    return {name: sha256(path) for name, path in files.items()}


def runtime() -> dict[str, str]:
    import importlib.metadata as md
    versions = {"python": platform.python_version()}
    for package in ("numpy", "scipy", "scikit-learn", "lightgbm", "xgboost", "shap", "pydantic"):
        versions[package] = md.version(package)
    return versions


class GateFailure(RuntimeError):
    pass


def run(data_dir: Path, models_dir: Path, out_dir: Path, *, seeds: tuple[int, ...] = SEEDS, log=print,
        cross_sources: dict[str, Path] | None = None) -> EvaluationReport:
    if len(seeds) < 2 or len(set(seeds)) != len(seeds):
        raise ValueError("at least two distinct seeds required for a sample SD")
    expected = json.loads((data_dir / "metrics.json").read_text(encoding="utf-8"))
    hp_expected = {"logistic_c": LR_C, "tree": TreeHyperparameters().model_dump()}
    if expected.get("hyperparameters") != hp_expected or expected.get("calibration_method") != "sigmoid":
        raise GateFailure("metrics.json hyperparameters/calibration differ from the current defaults")
    splits = load_splits(data_dir)
    train, calibration, test = splits
    population = {json.loads(line)["sample_id"]: json.loads(line)
                  for line in (data_dir / "population.jsonl").read_text(encoding="utf-8").splitlines() if line}
    latent = {sid: float(r["latent_default_probability"]) for sid, r in population.items()}
    shipped = load_shipped(models_dir)

    log("Gate: recomputing shipped-model metrics on the canonical test split")
    gate, shipped_test, path_gap = run_gate(shipped, test, expected)
    if not gate.passed:
        raise GateFailure("shipped models do not reproduce metrics.json: " + gate.model_dump_json())
    shipped_cal = shipped_predictions(shipped, calibration)
    _, y_cal = xy(calibration)
    _, y_test = xy(test)

    full = full_dataset(splits)
    log(f"1. Seeds {list(seeds)}")
    seeds_exp, fitted = seeds_experiment(full, latent, seeds, log)
    comp = comparison(seeds_exp)
    log("3. Five-fold cross-validation")
    cv = cross_validation(full, out_dir, test.identity.dataset_id, log)
    log("4-5. Confusion matrix and ROC (canonical test)")
    cm = confusion_matrix(comp, shipped_cal, shipped_test, y_cal, y_test)
    roc_section = roc(shipped_test, np.asarray([latent[s] for s in test.sample_ids]), y_test)
    log("6. Training vs validation curves (shipped models)")
    curves = fit_curves(shipped, train, calibration)
    log("7. Ablation")
    features_block, feature_runs = feature_ablation(full, seeds, log)
    direct_gap = max(abs(d.metrics[m] - s.metrics.model_dump()[m])
                     for a in ALGORITHMS for d, s in zip(feature_runs[("full", a)], seeds_exp.models[a].per_seed)
                     for m in ABLATION_METRICS)
    if direct_gap > 1e-9:
        raise RuntimeError(f"direct estimator path disagrees with fit_calibrated ({direct_gap})")
    windows_block, window_gap = window_ablation(full, population, seeds, feature_runs, log)
    calibration_block = calibration_ablation(fitted, seeds)
    log("8. Explainability (shipped LightGBM, app TreeSHAP settings)")
    explain = explainability(shipped, test, shipped_test[PRIMARY]["calibrated"])
    cross = None
    if cross_sources:
        log("Cross-dataset generalisation")
        sources = {"A": data_dir} | {k: v for k, v in cross_sources.items() if k != "A"}
        cross = cross_dataset(sources, seeds, {"A": fitted}, log)

    return EvaluationReport(
        title=TITLE, scope=ValidationScope.SYNTHETIC_DEMO, dataset_id=test.identity.dataset_id, caveat=REPORT_CAVEAT,
        seeds=tuple(seeds), positive_class=POSITIVE_CLASS, primary_model=PRIMARY, conventions=CONVENTIONS,
        hyperparameters={"logistic_c": LR_C, "tree": TreeHyperparameters().model_dump()},
        inputs_sha256=input_fingerprints(data_dir, models_dir), runtime=runtime(), gate=gate,
        consistency_checks={"gate_per_row_vs_vectorised_max_abs": path_gap,
                            "direct_vs_fit_calibrated_full_model_max_abs_metric": direct_gap,
                            "population_90d_vs_canonical_values_max_abs": window_gap},
        seeds_experiment=seeds_exp, comparison=comp, cross_validation=cv, confusion_matrix=cm, roc=roc_section,
        fit_curves=curves,
        ablation={"feature_groups": features_block, "history_window": windows_block, "calibration": calibration_block},
        explainability=explain, cross_dataset=cross)


def write_report(report: EvaluationReport, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "report.json"
    path.write_text(report.model_dump_json(indent=1) + "\n", encoding="utf-8")
    return path
