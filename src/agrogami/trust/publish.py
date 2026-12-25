"""Writes the numbers shown on the public model card and pitch pages.

The pages are static, so visitors need no access code and the API need not be running. Every figure is
calculated here and formatted as text; the frontend only displays it.

Run again after scripts/evaluate_models.py, or after changing a cost input:
    python -m agrogami.trust.publish
"""
from decimal import ROUND_HALF_UP, Decimal
import json
from pathlib import Path

from agrogami.evaluation.contracts import EvaluationReport, Summary

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "data/evaluation/report.json"
OUTPUT = ROOT / "frontend/src/components/trust"
SEED_METRICS = ("roc_auc", "recall", "precision", "accuracy", "brier")

# Inputs of the cost page. Each one is quoted, with its source, in frontend/src/components/trust/pitch.json.
VM_USD_PER_HOUR = Decimal("0.104")    # Azure Standard_B2s_v2, Linux, pay as you go; the Korea Central list price
HOURS_PER_MONTH = 730                 # the month length Azure price estimates use
TAKA_PER_USD = Decimal("124.70")      # Bangladesh Bank weighted average, 2026-12-17
PRICE_TAKA = Decimal("100")           # our own untested price per completed assessment
VOLUMES = (250, 1000, 5000)           # examples, not forecasts; 250 is the planned pilot
MFI_MICROENTERPRISES = 3_600_000      # ADB, FY2021


def _number(value: float | None) -> str | None:
    return None if value is None else f"{value:.3f}"


def _summary(value: Summary) -> dict[str, str | None]:
    return {"mean": _number(value.mean), "sd": _number(value.sd)}


def model_card(report: EvaluationReport) -> dict:
    canonical = {curve.name: curve for curve in report.roc.curves}
    checks = report.gate.models
    primary = report.primary_model
    nobody = report.seeds_experiment.references["flag_nobody"].summary["accuracy"]
    auc = report.seeds_experiment.models[primary].summary["roc_auc"].mean
    default_rate = report.roc.defaults / report.roc.rows
    return {
        "scope": report.scope.value,
        "dataset_id": report.dataset_id,
        "primary_model": primary,
        "test_rows": report.roc.rows,
        "test_defaults": report.roc.defaults,
        "seeds": len(report.seeds),
        "models": [{
            "name": name,
            "auc": _number(canonical[name].auc),
            "brier": _number(checks[name].recomputed_brier),
            "seed_auc": _summary(series.summary["roc_auc"]),
        } for name, series in report.seeds_experiment.models.items()],
        "primary_metrics": {metric: _summary(report.seeds_experiment.models[primary].summary[metric])
                            for metric in SEED_METRICS},
        "flag_nobody_accuracy": _number(nobody.mean),
        "auc_percent": f"{auc * 100:.0f}",
        # Brier score of giving every borrower the average default rate: p(1 - p).
        "average_risk_brier": _number(default_rate * (1 - default_rate)),
        "datasets": [{
            "name": dataset.name, "rows": dataset.rows, "default_rate": f"{dataset.default_rate:.1%}",
            "auc": _summary(next(cell for cell in report.cross_dataset.cells
                                 if (cell.train, cell.test) == ("A", dataset.name)).models[primary]["roc_auc"]),
            "rule_auc": _number(dataset.generating_rule_auc),
        } for dataset in report.cross_dataset.datasets],
        "features": [{"name": name, "share": f"{share:.0%}"} for name, share in
                     sorted(report.explainability.mean_abs_shap_share.items(), key=lambda item: -item[1])],
    }


def costs() -> dict:
    def taka(value: Decimal) -> str:
        return str(value.quantize(Decimal("0.01"), ROUND_HALF_UP))

    monthly = VM_USD_PER_HOUR * HOURS_PER_MONTH * TAKA_PER_USD
    return {
        "vm_usd_per_hour": str(VM_USD_PER_HOUR),
        "taka_per_usd": str(TAKA_PER_USD),
        "hosting_per_month": taka(monthly),
        "price": taka(PRICE_TAKA),
        "volumes": [{"assessments": count, "hosting_each": taka(monthly / count)} for count in VOLUMES],
        "one_assessment_each": taka(PRICE_TAKA * MFI_MICROENTERPRISES),
    }


def files() -> dict[Path, str]:
    report = EvaluationReport.model_validate_json(REPORT.read_bytes())
    return {OUTPUT / name: json.dumps(content, indent=2) + "\n"
            for name, content in (("model-card.json", model_card(report)), ("costs.json", costs()))}


if __name__ == "__main__":
    for path, content in files().items():
        path.write_text(content, encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(ROOT)}")
