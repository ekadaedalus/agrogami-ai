"""Run the offline fairness audit on SYNTHETIC audit attributes (audit mechanics, not fairness evidence).

Requires data/evaluation/report.json and oof_predictions.json from scripts/evaluate_models.py. Writes
data/evaluation/audit_groups.json, fairness_audit.json and AUDIT_GROUPS_DATA_CARD.md; prints the numbers.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from agrogami.evaluation.fairness_audit import FairnessAudit, run_audit  # noqa: E402


def _rate(r) -> str:
    if r.value is None:
        return "n/a"
    low, high = r.wilson_95
    return f"{r.value:.4f} [{low:.4f}, {high:.4f}]"


def summary_text(audit: FairnessAudit) -> str:
    out = [audit.label.upper(), f"{audit.model} out-of-fold predictions; {audit.threshold_rule}",
           "Fold thresholds: " + ", ".join(f"{k}: {v:.4f}" for k, v in audit.fold_thresholds.items()), ""]
    for scenario in audit.scenarios:
        out += [f"Scenario: {scenario.scenario}", f"  rule: {scenario.rule}", f"  expectation: {scenario.expectation}"]
        for a in scenario.attributes:
            out.append(f"  attribute {a.attribute}")
            out.append(f"    {'group':<8}{'n':>6}  {'default rate [Wilson 95%]':<29}{'flagged rate':<29}{'TPR':<29}"
                       f"{'FPR':<29}{'mean pred / observed':>22}")
            for g in a.groups:
                out.append(f"    {g.group:<8}{g.count:>6}  {_rate(g.default_rate):<29}{_rate(g.flagged_rate):<29}"
                           f"{_rate(g.tpr):<29}{_rate(g.fpr):<29}"
                           f"{g.mean_predicted_default_rate:>10.4f} / {g.observed_default_rate:.4f}")
            ci = a.equalized_odds_bootstrap_95
            out.append(f"    equalised-odds gap {a.equalized_odds_difference:.4f}, bootstrap 95% "
                       f"[{ci[0]:.4f}, {ci[1]:.4f}] ({a.bootstrap_replicates_used} replicates)")
        out.append("")
    out.append("Real-data fairness: " + audit.real_data_fairness)
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "synthetic")
    parser.add_argument("--evaluation", type=Path, default=ROOT / "data" / "evaluation")
    parser.add_argument("--model", choices=["logistic", "lightgbm", "xgboost"], default="lightgbm")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    _, audit = run_audit(args.data, args.evaluation, model=args.model, log=lambda line: None)
    print(summary_text(audit))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
