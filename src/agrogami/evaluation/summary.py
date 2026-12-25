"""Plain-text terminal summary of an EvaluationReport (formatting only; no new numbers)."""
from agrogami.evaluation.contracts import EvaluationReport, Summary


def _pm(s: Summary, digits: int = 4) -> str:
    if s.mean is None:
        return "n/a"
    return f"{s.mean:.{digits}f} ± {s.sd:.{digits}f}" if s.sd is not None else f"{s.mean:.{digits}f}"


def _v(x, digits: int = 4) -> str:
    return "n/a" if x is None else f"{x:+.{digits}f}"


def summary_text(r: EvaluationReport) -> str:
    out = [f"{r.title} — {r.dataset_id}", f"Scope {r.scope.value}. {r.caveat}", ""]
    out.append("Gate (calibrated, canonical test): " + ("PASSED" if r.gate.passed else "FAILED"))
    for name, g in r.gate.models.items():
        out.append(f"  {name:<9} AUC {g.recomputed_auc:.6f} (expected {g.expected_auc})  "
                   f"Brier {g.recomputed_brier:.6f} (expected {g.expected_brier})")
    out.append("")
    c = r.comparison
    out.append(f"Model comparison, mean ± sd over seeds {list(r.seeds)} (* = best mean among models)")
    width = 17
    out.append(f"{'':<16}" + "".join(f"{m:>{width}}" for m in c.columns))
    for row in c.rows:
        cells = "".join(f"{_pm(row.metrics[m]) + ('*' if m in row.best_in else ' '):>{width}}" for m in c.columns)
        out.append(f"{row.name:<16}{cells}")
    close = [f"{l.metric} ({l.best} vs {l.runner_up}: lead {l.lead:.4f})" for l in c.leads if l.lead_smaller_than_one_sd]
    out.append("Lead smaller than one sd: " + (", ".join(close) if close else "none"))
    out.append("")
    out.append("Five-fold CV, mean ± sd")
    for model, summary in r.cross_validation.summary.items():
        out.append(f"  {model:<9} AUC {_pm(summary['roc_auc'])}  F1 {_pm(summary['f1'])}  Brier {_pm(summary['brier'])}")
    cm = r.confusion_matrix
    k = cm.metrics.confusion
    out += ["", f"Confusion matrix ({cm.model}, canonical test, threshold {cm.threshold:.4f} by Youden on calibration):",
            f"  TP {k.tp}  FP {k.fp}  TN {k.tn}  FN {k.fn}   recall {cm.metrics.recall:.4f}  specificity "
            f"{cm.metrics.specificity:.4f}  precision {cm.metrics.precision:.4f}",
            f"  Footnote ({cm.footnote_model} at 0.5): {cm.footnote}"]
    out += ["", "ROC-AUC, shipped models on canonical test: " +
            ", ".join(f"{cv.name} {cv.auc:.4f}" for cv in r.roc.curves)]
    out += ["", "Fit diagnosis"]
    for curve in r.fit_curves.curves:
        n = curve.diagnosis.numbers
        if curve.model == "logistic":
            detail = (f"train {n['train_final']:.4f}, val {n['validation_final']:.4f}, gap {n['relative_gap']:.2%}, "
                      f"vs best tree {n['relative_excess_over_best_tree']:+.2%}")
        else:
            detail = (f"val min {n['validation_min']:.4f} at round {n['best_round']}, final {n['validation_final']:.4f} "
                      f"(+{n['relative_rise_above_min']:.2%}), fall over last 10% {n['relative_fall_over_last_10pct']:.2%}")
        out.append(f"  {curve.model:<9} {curve.diagnosis.code:<13} {detail}")
    for key, block in r.ablation.items():
        out += ["", f"Ablation: {key} (LightGBM; change vs {block.reference_variant})"]
        for variant in block.variants:
            m = variant.models["lightgbm"]
            cells = "  ".join(f"{name} {_pm(m.summary[name])} ({_v(m.change_vs_full[name].mean_change)})"
                              for name in block.metrics)
            extra = f" [rows {variant.rows}, dropped {variant.dropped_rows}]" if key == "history_window" else ""
            out.append(f"  {variant.name:<34}{cells}{extra}")
    e = r.explainability
    out += ["", f"Explainability ({e.model}, {e.rows} test borrowers; max additivity error {e.additivity_error_max:.2e})"]
    for name, value in sorted(e.mean_abs_shap.items(), key=lambda kv: -kv[1]):
        out.append(f"  {name:<28} mean|SHAP| {value:.4f}  share {e.mean_abs_shap_share[name]:.2%}  "
                   f"logistic coef {e.logistic_standardised_coefficients[name]:+.4f}")
    out.append("  Trait group: SHAP share / |logistic coef| share / rule weight share")
    for g in e.group_shares:
        out.append(f"  {g.group:<11} {g.shap_share:.2%} / {g.logistic_abs_coefficient_share:.2%} / "
                   f"{g.rule_weight_share:.2%} (weight {g.rule_weight})")
    for w in e.waterfalls:
        out.append(f"  {w.which}: {w.sample_id} label {w.label} p={w.calibrated_probability:.4f} margin {w.target_value:+.4f}")
    out += ["", cross_dataset_text(r)]
    return "\n".join(out)


def cross_dataset_text(r: EvaluationReport) -> str:
    x = r.cross_dataset
    if x is None:
        return "Cross-dataset generalisation: not run (datasets B/C absent)"
    names = [d.name for d in x.datasets]
    cell = {(c.train, c.test): c for c in x.cells}
    out = ["Cross-dataset generalisation (rows = train source, columns = test; diagonal = held-out split)"]
    for d in x.datasets:
        out.append(f"  {d.name}: {d.dataset_id} profile={d.profile} rows={d.rows} default rate {d.default_rate:.4f} "
                   f"rule AUC {d.generating_rule_auc:.4f}")
    for model in ("logistic", "lightgbm", "xgboost"):
        for metric in ("roc_auc", "f1", "recall", "brier"):
            out.append(f"  {model} {metric}")
            out.append("    " + f"{'train/test':<11}" + "".join(f"{n:>22}" for n in names))
            for a in names:
                out.append("    " + f"{a:<11}" + "".join(f"{_pm(cell[(a, b)].models[model][metric]):>22}" for b in names))
        out.append(f"  {model} mean predicted / observed default rate")
        for a in names:
            out.append("    " + f"{a:<11}" + "".join(
                f"{cell[(a, b)].models[model]['mean_predicted_default_rate'].mean:>11.4f}/"
                f"{cell[(a, b)].models[model]['observed_default_rate'].mean:<10.4f}" for b in names))
        out.append(f"  {model} AUC change vs within-dataset (paired by seed)")
        for a in names:
            out.append("    " + f"{a:<11}" + "".join(
                f"{'-' if a == b else _v(cell[(a, b)].drop_vs_within[model]['roc_auc'].mean_change):>22}" for b in names))
    out.append("  generating-rule AUC on the same evaluated rows (ceiling)")
    for a in names:
        out.append("    " + f"{a:<11}" + "".join(f"{_pm(cell[(a, b)].generating_rule_auc):>22}" for b in names))
    out.append("  " + x.caveat)
    return "\n".join(out)
